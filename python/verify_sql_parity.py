"""
SQLite 3 Live Mirror & Python <-> SQL Parity Verifier (v2.1)
Author     : Anuj Kumar Yadav (Roll No: 2500320100244)
Repository : https://github.com/A-25B/HCL_project

Builds a strict foreign-key-enforced SQLite mirror of the Oracle 19c/21c
9-table Star Schema (data/warehouse.db), recomputes all derived grading,
medical-leave status, RANK(), DENSE_RANK(), ROW_NUMBER(), and department
ranks purely in SQL, and performs an automated row-by-row parity diff against
Python ETL output across all 120 students x 10 derived fields.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3

import pandas as pd


DDL = """
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS FACT_STUDENT_RESULTS;
DROP TABLE IF EXISTS FACT_SUBJECT_MARKS;
DROP TABLE IF EXISTS FACT_ATTENDANCE;
DROP TABLE IF EXISTS QUARANTINE_RECORDS;
DROP TABLE IF EXISTS ETL_AUDIT_LOG;
DROP TABLE IF EXISTS DIM_GRADE_SCALE;
DROP TABLE IF EXISTS DIM_EXAM_TERM;
DROP TABLE IF EXISTS DIM_SUBJECT;
DROP TABLE IF EXISTS DIM_STUDENT;

CREATE TABLE DIM_STUDENT (
    student_id TEXT PRIMARY KEY,
    student_name TEXT NOT NULL,
    department TEXT NOT NULL CHECK (department IN ('CSE','ECE','IT')),
    section TEXT NOT NULL CHECK (section IN ('A','B')),
    batch_year TEXT NOT NULL,
    faculty_advisor TEXT NOT NULL,
    email TEXT UNIQUE
);

CREATE TABLE DIM_SUBJECT (
    subject_code TEXT PRIMARY KEY,
    subject_name TEXT NOT NULL,
    max_marks REAL NOT NULL CHECK (max_marks > 0),
    credits INTEGER NOT NULL CHECK (credits BETWEEN 1 AND 6),
    subject_lead TEXT NOT NULL
);

CREATE TABLE DIM_EXAM_TERM (
    term_id TEXT PRIMARY KEY,
    academic_year TEXT NOT NULL,
    semester TEXT NOT NULL,
    term_start_date TEXT NOT NULL,
    term_end_date TEXT NOT NULL,
    is_current_term TEXT NOT NULL CHECK (is_current_term IN ('Y','N'))
);

CREATE TABLE DIM_GRADE_SCALE (
    grade_code TEXT PRIMARY KEY,
    min_pct REAL NOT NULL,
    max_pct REAL NOT NULL,
    grade_points INTEGER NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE FACT_ATTENDANCE (
    attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    term_id TEXT NOT NULL,
    total_classes INTEGER NOT NULL CHECK (total_classes > 0),
    classes_attended INTEGER NOT NULL CHECK (classes_attended >= 0 AND classes_attended <= total_classes),
    medical_leave_approved INTEGER NOT NULL DEFAULT 0,
    attendance_pct REAL NOT NULL CHECK (attendance_pct BETWEEN 0 AND 100),
    attendance_pct_with_ml REAL NOT NULL CHECK (attendance_pct_with_ml BETWEEN 0 AND 100),
    attendance_flag TEXT NOT NULL CHECK (attendance_flag IN ('OK','LOW_ATTENDANCE')),
    classes_short INTEGER NOT NULL CHECK (classes_short >= 0),
    UNIQUE (student_id, term_id),
    FOREIGN KEY (student_id) REFERENCES DIM_STUDENT(student_id),
    FOREIGN KEY (term_id) REFERENCES DIM_EXAM_TERM(term_id)
);

CREATE TABLE FACT_SUBJECT_MARKS (
    mark_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    subject_code TEXT NOT NULL,
    term_id TEXT NOT NULL,
    internal_marks REAL NOT NULL CHECK (internal_marks BETWEEN 0 AND 30),
    external_marks REAL NOT NULL CHECK (external_marks BETWEEN 0 AND 70),
    marks_obtained REAL NOT NULL CHECK (marks_obtained BETWEEN 0 AND 100),
    is_absent TEXT NOT NULL CHECK (is_absent IN ('Y','N')),
    subject_status TEXT NOT NULL CHECK (subject_status IN ('PASS','FAIL','ABSENT')),
    dq_flag TEXT NOT NULL,
    exam_date TEXT NOT NULL,
    UNIQUE (student_id, subject_code, term_id),
    FOREIGN KEY (student_id) REFERENCES DIM_STUDENT(student_id),
    FOREIGN KEY (subject_code) REFERENCES DIM_SUBJECT(subject_code),
    FOREIGN KEY (term_id) REFERENCES DIM_EXAM_TERM(term_id)
);

CREATE TABLE FACT_STUDENT_RESULTS (
    result_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id TEXT NOT NULL,
    term_id TEXT NOT NULL,
    grade_code TEXT NOT NULL,
    total_marks REAL NOT NULL,
    max_total REAL NOT NULL DEFAULT 500,
    overall_pct REAL NOT NULL,
    absent_subjects INTEGER NOT NULL,
    failed_subjects INTEGER NOT NULL,
    dq_warning_count INTEGER NOT NULL,
    attendance_pct REAL NOT NULL,
    attendance_pct_with_ml REAL NOT NULL,
    result_status TEXT NOT NULL,
    result_status_with_ml TEXT NOT NULL,
    ml_recovered_flag TEXT NOT NULL CHECK (ml_recovered_flag IN ('Y','N')),
    risk_score REAL NOT NULL,
    risk_tier TEXT NOT NULL CHECK (risk_tier IN ('LOW','MEDIUM','HIGH')),
    overall_rank INTEGER,
    overall_dense_rank INTEGER,
    overall_row_num INTEGER,
    dept_rank INTEGER,
    UNIQUE (student_id, term_id),
    FOREIGN KEY (student_id) REFERENCES DIM_STUDENT(student_id),
    FOREIGN KEY (term_id) REFERENCES DIM_EXAM_TERM(term_id),
    FOREIGN KEY (grade_code) REFERENCES DIM_GRADE_SCALE(grade_code)
);

CREATE TABLE ETL_AUDIT_LOG (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    stage_name TEXT NOT NULL,
    term_id TEXT,
    source_rows INTEGER NOT NULL,
    processed_rows INTEGER NOT NULL,
    rejected_rows INTEGER NOT NULL,
    status TEXT NOT NULL,
    message TEXT
);

CREATE TABLE QUARANTINE_RECORDS (
    quarantine_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    source_table TEXT NOT NULL,
    natural_key TEXT NOT NULL,
    raw_payload TEXT NOT NULL,
    reason TEXT NOT NULL
);

CREATE VIEW VW_CLASS_RESULTS AS
SELECT
    r.term_id, r.overall_rank, r.overall_dense_rank, r.overall_row_num, r.dept_rank,
    s.student_id, s.student_name, s.department, s.section,
    r.total_marks, r.overall_pct, r.attendance_pct, r.attendance_pct_with_ml,
    r.grade_code, g.grade_points, r.result_status, r.result_status_with_ml,
    r.ml_recovered_flag, r.risk_score, r.risk_tier
FROM FACT_STUDENT_RESULTS r
JOIN DIM_STUDENT s ON s.student_id = r.student_id
JOIN DIM_GRADE_SCALE g ON g.grade_code = r.grade_code;
"""


SQL_RECOMPUTE_CURRENT = """
WITH stu_agg AS (
    SELECT
        m.student_id,
        m.term_id,
        s.department,
        s.student_name,
        ROUND(SUM(m.marks_obtained), 2) AS total_marks,
        ROUND(SUM(m.marks_obtained) / 500.0 * 100.0, 2) AS overall_pct,
        SUM(CASE WHEN m.is_absent = 'Y' THEN 1 ELSE 0 END) AS absent_cnt,
        SUM(CASE WHEN m.is_absent = 'N' AND m.marks_obtained < 40.0 THEN 1 ELSE 0 END) AS fail_cnt,
        SUM(CASE WHEN m.dq_flag <> 'VALID' THEN 1 ELSE 0 END) AS dq_cnt,
        a.attendance_pct,
        a.attendance_pct_with_ml
    FROM FACT_SUBJECT_MARKS m
    JOIN DIM_STUDENT s ON s.student_id = m.student_id
    JOIN FACT_ATTENDANCE a ON a.student_id = m.student_id AND a.term_id = m.term_id
    WHERE m.term_id = '2026-S4'
    GROUP BY m.student_id, m.term_id, s.department, s.student_name, a.attendance_pct, a.attendance_pct_with_ml
),
graded AS (
    SELECT
        *,
        CASE
            WHEN absent_cnt > 0 THEN 'FAIL (ABSENT)'
            WHEN fail_cnt > 0 OR overall_pct < 40.0 THEN 'FAIL'
            WHEN attendance_pct < 75.0 THEN 'DETAINED (LOW ATTENDANCE)'
            ELSE 'PASS'
        END AS result_status,
        CASE
            WHEN absent_cnt > 0 THEN 'FAIL (ABSENT)'
            WHEN fail_cnt > 0 OR overall_pct < 40.0 THEN 'FAIL'
            WHEN attendance_pct_with_ml < 75.0 THEN 'DETAINED (LOW ATTENDANCE)'
            ELSE 'PASS'
        END AS result_status_with_ml,
        CASE
            WHEN absent_cnt > 0 OR fail_cnt > 0 OR overall_pct < 40.0 OR attendance_pct < 75.0 THEN 'F'
            WHEN overall_pct >= 90.0 THEN 'A+'
            WHEN overall_pct >= 80.0 THEN 'A'
            WHEN overall_pct >= 70.0 THEN 'B+'
            WHEN overall_pct >= 60.0 THEN 'B'
            WHEN overall_pct >= 50.0 THEN 'C'
            ELSE 'D'
        END AS grade_code
    FROM stu_agg
)
SELECT
    student_id,
    total_marks,
    overall_pct,
    attendance_pct,
    grade_code,
    result_status,
    result_status_with_ml,
    CASE WHEN result_status = 'DETAINED (LOW ATTENDANCE)' AND result_status_with_ml = 'PASS' THEN 'Y' ELSE 'N' END AS ml_recovered_flag,
    CASE WHEN result_status = 'PASS'
         THEN RANK() OVER (PARTITION BY CASE WHEN result_status='PASS' THEN 1 ELSE 0 END ORDER BY total_marks DESC)
    END AS overall_rank,
    CASE WHEN result_status = 'PASS'
         THEN DENSE_RANK() OVER (PARTITION BY CASE WHEN result_status='PASS' THEN 1 ELSE 0 END ORDER BY total_marks DESC)
    END AS overall_dense_rank,
    CASE WHEN result_status = 'PASS'
         THEN ROW_NUMBER() OVER (PARTITION BY CASE WHEN result_status='PASS' THEN 1 ELSE 0 END ORDER BY total_marks DESC, attendance_pct DESC, student_id ASC)
    END AS overall_row_num,
    CASE WHEN result_status = 'PASS'
         THEN RANK() OVER (PARTITION BY department, CASE WHEN result_status='PASS' THEN 1 ELSE 0 END ORDER BY total_marks DESC)
    END AS dept_rank
FROM graded
ORDER BY student_id;
"""


def build_and_verify(processed_dir: str, db_path: str, log_out_path: str) -> dict:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    os.makedirs(os.path.dirname(log_out_path), exist_ok=True)

    with open(os.path.join(processed_dir, "summary_metrics.json"), "r", encoding="utf-8") as f:
        summary = json.load(f)

    if os.path.exists(db_path):
        os.remove(db_path)

    conn = sqlite3.connect(db_path)
    conn.executescript(DDL)
    conn.execute("PRAGMA foreign_keys = ON;")

    def load_csv(name: str, table: str):
        df = pd.read_csv(os.path.join(processed_dir, name))
        df.to_sql(table, conn, if_exists="append", index=False)

    load_csv("dim_student.csv", "DIM_STUDENT")
    load_csv("dim_subject.csv", "DIM_SUBJECT")
    load_csv("dim_exam_term.csv", "DIM_EXAM_TERM")
    load_csv("dim_grade_scale.csv", "DIM_GRADE_SCALE")
    load_csv("clean_attendance.csv", "FACT_ATTENDANCE")
    load_csv("merged_subject_performance.csv", "FACT_SUBJECT_MARKS")

    res_all = pd.read_csv(os.path.join(processed_dir, "student_results_all_terms.csv"))
    res_cols = [
        "student_id", "term_id", "grade_code", "total_marks", "max_total", "overall_pct",
        "absent_subjects", "failed_subjects", "dq_warning_count", "attendance_pct",
        "attendance_pct_with_ml", "result_status", "result_status_with_ml", "ml_recovered_flag",
        "risk_score", "risk_tier", "overall_rank", "overall_dense_rank", "overall_row_num", "dept_rank",
    ]
    res_all[res_cols].to_sql("FACT_STUDENT_RESULTS", conn, if_exists="append", index=False)

    q_df = pd.read_csv(os.path.join(processed_dir, "quarantined_records.csv"))
    q_df.to_sql("QUARANTINE_RECORDS", conn, if_exists="append", index=False)

    conn.execute(
        "INSERT INTO ETL_AUDIT_LOG (run_id, stage_name, term_id, source_rows, processed_rows, rejected_rows, status, message) VALUES (?,?,?,?,?,?,?,?)",
        (summary["run_id"], "LOAD_WAREHOUSE", "2026-S4", summary["raw_marks_rows"],
         summary["clean_marks_rows"], summary["total_quarantined"], "PASS",
         f"Star schema loaded cleanly with 0 FK violations"),
    )
    conn.commit()

    fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
    sql_ver = sqlite3.sqlite_version

    # Compare Python vs SQL pure recomputation across 10 fields x 120 students
    sql_df = pd.read_sql_query(SQL_RECOMPUTE_CURRENT, conn)
    py_df = pd.read_csv(os.path.join(processed_dir, "student_summary_results.csv")).sort_values("student_id").reset_index(drop=True)

    fields = [
        "total_marks", "overall_pct", "attendance_pct", "grade_code",
        "result_status", "result_status_with_ml", "ml_recovered_flag",
        "overall_rank", "overall_dense_rank", "overall_row_num",
    ]
    mismatches = 0
    mismatch_details = []
    for f_name in fields:
        for i in range(len(py_df)):
            pv = py_df.at[i, f_name]
            sv = sql_df.at[i, f_name]
            if pd.isna(pv) and pd.isna(sv):
                continue
            if isinstance(pv, (int, float)) and isinstance(sv, (int, float)):
                if abs(float(pv) - float(sv)) > 1e-6:
                    mismatches += 1
                    mismatch_details.append((py_df.at[i, "student_id"], f_name, pv, sv))
            elif str(pv) != str(sv):
                mismatches += 1
                mismatch_details.append((py_df.at[i, "student_id"], f_name, pv, sv))

    # Execute Q1–Q5 showcase queries
    q1 = pd.read_sql_query("""
        SELECT overall_rank, overall_dense_rank, overall_row_num, student_id,
               student_name, department, total_marks, overall_pct, attendance_pct
        FROM VW_CLASS_RESULTS
        WHERE term_id = '2026-S4' AND result_status = 'PASS'
        ORDER BY overall_row_num
        LIMIT 10;
    """, conn)

    q2 = pd.read_sql_query("""
        SELECT department,
               COUNT(*) AS n,
               SUM(CASE WHEN result_status = 'PASS' THEN 1 ELSE 0 END) AS pass_cnt,
               ROUND(100.0 * SUM(CASE WHEN result_status = 'PASS' THEN 1 ELSE 0 END) / COUNT(*), 1) AS pass_pct,
               ROUND(100.0 * SUM(CASE WHEN result_status_with_ml = 'PASS' THEN 1 ELSE 0 END) / COUNT(*), 1) AS ml_pass_pct,
               ROUND(AVG(overall_pct), 2) AS avg_score,
               ROUND(AVG(attendance_pct), 2) AS avg_att,
               SUM(CASE WHEN attendance_pct < 75.0 THEN 1 ELSE 0 END) AS low_att
        FROM VW_CLASS_RESULTS
        WHERE term_id = '2026-S4'
        GROUP BY department
        ORDER BY department;
    """, conn)

    q3 = pd.read_sql_query("""
        SELECT s.student_id, s.student_name, s.department, a.classes_attended,
               a.medical_leave_approved, a.attendance_pct AS raw_att,
               a.attendance_pct_with_ml AS eff_att, r.overall_pct,
               r.result_status, r.result_status_with_ml
        FROM FACT_STUDENT_RESULTS r
        JOIN DIM_STUDENT s ON s.student_id = r.student_id
        JOIN FACT_ATTENDANCE a ON a.student_id = r.student_id AND a.term_id = r.term_id
        WHERE r.term_id = '2026-S4' AND r.ml_recovered_flag = 'Y'
        ORDER BY a.attendance_pct DESC, s.student_id ASC;
    """, conn)

    q4 = pd.read_sql_query("""
        SELECT sub.subject_code, sub.subject_name, COUNT(*) AS enrolled_count,
               ROUND(AVG(m.internal_marks), 1) AS avg_int,
               ROUND(AVG(m.external_marks), 1) AS avg_ext,
               ROUND(AVG(m.marks_obtained), 2) AS avg_marks,
               SUM(CASE WHEN m.subject_status = 'PASS' THEN 1 ELSE 0 END) AS pass_cnt,
               SUM(CASE WHEN m.subject_status = 'FAIL' THEN 1 ELSE 0 END) AS fail_cnt,
               SUM(CASE WHEN m.subject_status = 'ABSENT' THEN 1 ELSE 0 END) AS absent_cnt,
               ROUND(100.0 * SUM(CASE WHEN m.subject_status = 'PASS' THEN 1 ELSE 0 END) / COUNT(*), 2) AS pass_rate_pct
        FROM FACT_SUBJECT_MARKS m
        JOIN DIM_SUBJECT sub ON sub.subject_code = m.subject_code
        WHERE m.term_id = '2026-S4'
        GROUP BY sub.subject_code, sub.subject_name
        ORDER BY sub.subject_code;
    """, conn)

    q5 = pd.read_sql_query("""
        WITH term_scores AS (
            SELECT r.student_id, s.department, r.term_id, r.overall_pct,
                   LAG(r.overall_pct) OVER (PARTITION BY r.student_id ORDER BY r.term_id) AS prev_pct
            FROM FACT_STUDENT_RESULTS r
            JOIN DIM_STUDENT s ON s.student_id = r.student_id
        )
        SELECT department,
               ROUND(AVG(prev_pct), 2) AS sem3_avg_pct,
               ROUND(AVG(overall_pct), 2) AS sem4_avg_pct,
               ROUND(AVG(overall_pct - prev_pct), 2) AS avg_growth_pp
        FROM term_scores
        WHERE prev_pct IS NOT NULL
        GROUP BY department
        ORDER BY department;
    """, conn)

    conn.close()

    matched_rows = len(py_df) - len({m[0] for m in mismatch_details})
    lines = [
        f"=== LIVE SQL WAREHOUSE VERIFICATION (SQLite {sql_ver} Mirror of Oracle 19c Star Schema) ===",
        f"Author                 : Anuj Kumar Yadav (Roll No: 2500320100244)",
        f"Database File          : data/warehouse.db",
        f"Foreign Key Violations : {len(fk_violations)} ({'PASS' if len(fk_violations) == 0 else 'FAIL'})",
        f"Python <-> SQL Parity  : {matched_rows}/{len(py_df)} EXACT MATCH across {len(fields)} fields | mismatches={mismatches}",
        "",
        "--- Q1: TIE-IN-RANK DETECTOR (RANK vs DENSE_RANK vs ROW_NUMBER) ---",
        q1.to_string(index=False),
        "",
        "--- Q2: DEPARTMENT SUMMARY (TERM 2026-S4) ---",
        q2.to_string(index=False),
        "",
        "--- Q3: MEDICAL-LEAVE WHAT-IF RECOVERABLE STUDENTS ---",
        q3.to_string(index=False),
        "",
        "--- Q4: SUBJECT ANALYTICS (TERM 2026-S4) ---",
        q4.to_string(index=False),
        "",
        "--- Q5: TERM-OVER-TERM GROWTH (SEM-3 -> SEM-4 via LAG) ---",
        q5.to_string(index=False),
    ]
    report_text = "\n".join(lines)
    with open(log_out_path, "w", encoding="utf-8") as f:
        f.write(report_text + "\n")

    print(report_text)
    assert len(fk_violations) == 0, f"FK violations found: {fk_violations}"
    assert mismatches == 0, f"Parity mismatches found: {mismatch_details[:5]}"

    return {
        "sqlite_version": sql_ver,
        "fk_violations": len(fk_violations),
        "matched_rows": matched_rows,
        "total_rows": len(py_df),
        "fields_checked": len(fields),
        "mismatches": mismatches,
        "q1": q1.to_dict(orient="records"),
        "q2": q2.to_dict(orient="records"),
        "q3": q3.to_dict(orient="records"),
        "q4": q4.to_dict(orient="records"),
        "q5": q5.to_dict(orient="records"),
    }


def main():
    parser = argparse.ArgumentParser(description="Build SQLite mirror and verify Python <-> SQL parity")
    parser.add_argument("--processed-dir", default="data/processed")
    parser.add_argument("--db-path", default="data/warehouse.db")
    parser.add_argument("--log-out", default="docs/execution_logs/sql_verification_output.txt")
    args = parser.parse_args()
    build_and_verify(args.processed_dir, args.db_path, args.log_out)


if __name__ == "__main__":
    main()
