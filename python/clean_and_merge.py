"""
Student Performance & Attendance ETL Pipeline (v2.1)
Author     : Anuj Kumar Yadav (Roll No: 2500320100244)
Repository : https://github.com/A-25B/HCL_project

Production-grade CLI pipeline using configurable grading policy, structured
logging, exception-safe token parsing, full row-lineage reconciliation,
SHA-256 dataset checksums, tie-aware merit ranking, what-if medical-leave
simulation, and composite early-warning risk scoring.

Usage:
    python python/clean_and_merge.py \
        --data-dir data/raw \
        --out-dir data/processed \
        --config config/grading_policy.json \
        --log-dir logs
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import os
import re
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd


def setup_logger(log_dir: str) -> logging.Logger:
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger("student_etl")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(os.path.join(log_dir, "etl_run.log"), mode="w", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


def load_policy(config_path: str) -> dict[str, Any]:
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_mark(val: Any, absent_tokens: set[str]) -> tuple[float, str, str | None, str]:
    """
    Exception-safe mark parser.
    Returns: (effective_mark, is_absent, dq_issue, resolution_category)
    resolution_category in {'VALID', 'ABSENT', 'CLAMPED', 'SANITIZED', 'INVALID_TOKEN'}
    """
    if pd.isna(val):
        return 0.0, "Y", "absent_null", "ABSENT"

    raw_str = str(val).strip()
    upper = raw_str.upper()

    if upper in absent_tokens:
        label = upper if upper else "EMPTY"
        return 0.0, "Y", f"absent_token({label})", "ABSENT"

    sanitized = False
    if re.fullmatch(r"-?\d+(\.\d+)?%", raw_str):
        raw_str = raw_str[:-1]
        sanitized = True

    try:
        num = float(raw_str)
    except ValueError:
        return 0.0, "N", f"corrupt_non_numeric({upper})", "INVALID_TOKEN"

    if num > 100.0:
        return 100.0, "N", f"out_of_range_high({int(num) if num.is_integer() else num}->100)", "CLAMPED"
    if num < 0.0:
        return 0.0, "N", f"out_of_range_neg({int(num) if num.is_integer() else num}->0)", "CLAMPED"
    if sanitized:
        clean_num = int(num) if num.is_integer() else num
        return float(num), "N", f"stripped_percent_sign({upper}->{clean_num})", "SANITIZED"

    return float(num), "N", None, "VALID"


def get_letter_grade(overall_pct: float, absent_cnt: int, fail_cnt: int, att_pct: float, att_threshold: float) -> str:
    if absent_cnt > 0 or fail_cnt > 0 or overall_pct < 40.0 or att_pct < att_threshold:
        return "F"
    if overall_pct >= 90.0:
        return "A+"
    if overall_pct >= 80.0:
        return "A"
    if overall_pct >= 70.0:
        return "B+"
    if overall_pct >= 60.0:
        return "B"
    if overall_pct >= 50.0:
        return "C"
    return "D"


def get_result_status(overall_pct: float, absent_cnt: int, fail_cnt: int, att_pct: float, att_threshold: float) -> str:
    if absent_cnt > 0:
        return "FAIL (ABSENT)"
    if fail_cnt > 0 or overall_pct < 40.0:
        return "FAIL"
    if att_pct < att_threshold:
        return "DETAINED (LOW ATTENDANCE)"
    return "PASS"


def get_grade_points(grade_code: str) -> int:
    return {"A+": 10, "A": 9, "B+": 8, "B": 7, "C": 6, "D": 5, "F": 0}[grade_code]


def compute_risk_score(
    att_pct: float,
    overall_pct: float,
    absent_cnt: int,
    fail_cnt: int,
    prev_pct: float | None,
    weights: dict[str, float],
) -> float:
    att_gap = min(100.0, max(0.0, (85.0 - att_pct) * (100.0 / 30.0)))
    acad_gap = min(100.0, max(0.0, (70.0 - overall_pct) * (100.0 / 40.0)))
    fail_pen = min(100.0, (absent_cnt + fail_cnt) * 50.0) if (absent_cnt + fail_cnt) > 0 else 0.0
    decline_pen = min(100.0, (prev_pct - overall_pct) * 5.0) if (prev_pct is not None and overall_pct < prev_pct) else 0.0
    score = (
        weights["attendance_gap"] * att_gap
        + weights["academic_gap"] * acad_gap
        + weights["fail_absent_penalty"] * fail_pen
        + weights["term_decline_penalty"] * decline_pen
    )
    return round(min(100.0, max(0.0, score)), 2)


def run_pipeline(data_dir: str, out_dir: str, config_path: str, log_dir: str) -> dict[str, Any]:
    os.makedirs(out_dir, exist_ok=True)
    logger = setup_logger(log_dir)
    policy = load_policy(config_path)

    run_id = f"RUN-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    att_threshold = float(policy["attendance_threshold_pct"])
    pass_mark = float(policy["subject_pass_mark"])
    absent_tokens = {tok.strip().upper() for tok in policy["absent_tokens"]}
    current_term = policy["current_term_id"]
    prev_term = policy["previous_term_id"]
    weights = policy["risk_weights"]

    logger.info("Starting ETL run %s | policy v%s | owner=%s (%s)",
                run_id, policy["policy_version"], policy["project_owner"], policy["roll_number"])

    # Strict string typing avoids silent Pandas NaN/float coercion
    stu_path = os.path.join(data_dir, "master_students.csv")
    sub_path = os.path.join(data_dir, "master_subjects.csv")
    marks_path = os.path.join(data_dir, "raw_student_marks.csv")
    att_path = os.path.join(data_dir, "raw_student_attendance.csv")

    dim_student = pd.read_csv(stu_path, dtype=str, keep_default_na=False)
    dim_subject = pd.read_csv(sub_path, dtype=str, keep_default_na=False)
    raw_marks = pd.read_csv(marks_path, dtype=str, keep_default_na=False)
    raw_att = pd.read_csv(att_path, dtype=str, keep_default_na=False)

    raw_marks_count = len(raw_marks)
    raw_att_count = len(raw_att)
    logger.info("Loaded raw_marks=%d rows, raw_attendance=%d rows", raw_marks_count, raw_att_count)

    valid_students = set(dim_student["student_id"].str.strip().str.upper())
    anomalies: list[dict[str, str]] = []
    quarantined: list[dict[str, str]] = []

    def log_anomaly(key: str, category: str, raw_val: str, resolved: str, action: str, severity: str):
        anomalies.append({
            "natural_key": key,
            "category": category,
            "raw_value": raw_val,
            "resolved_value": resolved,
            "rule_action": action,
            "severity": severity,
        })

    # ---- STEP 1: Whitespace & Casing Standardization on Marks ----
    for idx, row in raw_marks.iterrows():
        raw_sid = row["student_id"]
        clean_sid = raw_sid.strip().upper()
        if raw_sid != clean_sid:
            log_anomaly(
                f"{clean_sid}|{row['subject_code'].strip().upper()}|{row['term_id'].strip().upper()}",
                "Whitespace/Casing",
                repr(raw_sid),
                clean_sid,
                "TRIM_UPPER",
                "LOW",
            )
            raw_marks.at[idx, "student_id"] = clean_sid
        raw_marks.at[idx, "subject_code"] = row["subject_code"].strip().upper()
        raw_marks.at[idx, "term_id"] = row["term_id"].strip().upper()

    # ---- STEP 2: Deduplicate Marks ----
    dedup_keys_m = ["student_id", "subject_code", "term_id"]
    dup_mask_m = raw_marks.duplicated(subset=dedup_keys_m, keep="first")
    for _, row in raw_marks[dup_mask_m].iterrows():
        log_anomaly(
            f"{row['student_id']}|{row['subject_code']}|{row['term_id']}",
            "Duplicate Row",
            f"marks={row['marks_obtained']}",
            "REMOVED",
            "DEDUP_KEEP_FIRST",
            "MEDIUM",
        )
    marks_dedup = raw_marks[~dup_mask_m].copy()
    marks_dups_removed = int(dup_mask_m.sum())

    # ---- STEP 3: Quarantine Orphan Students in Marks ----
    orphan_mask_m = ~marks_dedup["student_id"].isin(valid_students)
    for _, row in marks_dedup[orphan_mask_m].iterrows():
        nk = f"{row['student_id']}|{row['subject_code']}|{row['term_id']}"
        log_anomaly(nk, "Orphan Student", f"marks={row['marks_obtained']}", "QUARANTINED", "MOVE_TO_DEAD_LETTER", "HIGH")
        quarantined.append({
            "run_id": run_id,
            "source_table": "raw_student_marks.csv",
            "natural_key": nk,
            "raw_payload": json.dumps(row.to_dict()),
            "reason": "ORPHAN_STUDENT_ID_NOT_IN_DIM_STUDENT",
        })
    marks_valid_fk = marks_dedup[~orphan_mask_m].copy()
    marks_orphans_quarantined = int(orphan_mask_m.sum())

    # ---- STEP 4: Parse Marks & Detect Absent / Clamped / Sanitized / Corrupt ----
    clean_marks_records = []
    for _, row in marks_valid_fk.iterrows():
        sid, scode, tid = row["student_id"], row["subject_code"], row["term_id"]
        raw_m = row["marks_obtained"]
        eff_mark, is_abs, dq_issue, cat = parse_mark(raw_m, absent_tokens)
        if cat != "VALID":
            sev = "HIGH" if cat in {"CLAMPED", "INVALID_TOKEN"} else "MEDIUM"
            log_anomaly(
                f"{sid}|{scode}|{tid}",
                cat,
                repr(raw_m),
                f"{int(eff_mark) if eff_mark.is_integer() else eff_mark} (absent={is_abs})",
                dq_issue or cat,
                sev,
            )
            if cat == "INVALID_TOKEN":
                quarantined.append({
                    "run_id": run_id,
                    "source_table": "raw_student_marks.csv",
                    "natural_key": f"{sid}|{scode}|{tid}",
                    "raw_payload": json.dumps(row.to_dict()),
                    "reason": f"CORRUPT_NON_NUMERIC_TOKEN:{raw_m}",
                })

        # Keep internal + external strictly within [0..30] & [0..70] and aligned with effective mark
        raw_int = float(row["internal_marks"]) if re.fullmatch(r"\d+(\.\d+)?", row["internal_marks"].strip()) else 0.0
        raw_ext = float(row["external_marks"]) if re.fullmatch(r"\d+(\.\d+)?", row["external_marks"].strip()) else 0.0
        if is_abs == "Y" or cat == "INVALID_TOKEN":
            i_clean, e_clean = 0.0, 0.0
        elif cat in {"CLAMPED", "SANITIZED"}:
            i_clean = min(30.0, round(eff_mark * 0.30, 2))
            e_clean = round(eff_mark - i_clean, 2)
        else:
            i_clean = float(np.clip(raw_int, 0.0, 30.0))
            e_clean = float(np.clip(raw_ext, 0.0, 70.0))

        sub_status = "ABSENT" if is_abs == "Y" else ("PASS" if eff_mark >= pass_mark else "FAIL")
        clean_marks_records.append({
            "student_id": sid,
            "subject_code": scode,
            "term_id": tid,
            "internal_marks": round(i_clean, 2),
            "external_marks": round(e_clean, 2),
            "marks_obtained": round(eff_mark, 2),
            "is_absent": is_abs,
            "subject_status": sub_status,
            "dq_flag": dq_issue or "VALID",
            "exam_date": row["exam_date"].strip(),
        })

    clean_marks = pd.DataFrame(clean_marks_records)

    # ---- STEP 5: Clean Attendance ----
    raw_att["student_id"] = raw_att["student_id"].str.strip().str.upper()
    raw_att["term_id"] = raw_att["term_id"].str.strip().str.upper()
    dup_mask_a = raw_att.duplicated(subset=["student_id", "term_id"], keep="first")
    for _, row in raw_att[dup_mask_a].iterrows():
        log_anomaly(
            f"{row['student_id']}|{row['term_id']}",
            "Duplicate Row",
            f"attended={row['classes_attended']}/{row['total_classes']}",
            "REMOVED",
            "DEDUP_KEEP_FIRST",
            "MEDIUM",
        )
    att_dedup = raw_att[~dup_mask_a].copy()
    att_dups_removed = int(dup_mask_a.sum())

    clean_att_records = []
    for _, row in att_dedup.iterrows():
        sid, tid = row["student_id"], row["term_id"]
        tot = int(float(row["total_classes"]))
        att = int(float(row["classes_attended"]))
        ml = int(float(row["medical_leave_approved"]))
        if att > tot:
            log_anomaly(
                f"{sid}|{tid}",
                "Attendance > 100%",
                f"{att}/{tot}",
                f"{tot}/{tot} (100.0%)",
                "CAP_TO_TOTAL_CLASSES",
                "HIGH",
            )
            att = tot
        if att < 0:
            att = 0
        att_pct = round(att / tot * 100.0, 2)
        att_ml = min(tot, att + ml)
        att_pct_ml = round(att_ml / tot * 100.0, 2)
        flag = "LOW_ATTENDANCE" if att_pct < att_threshold else "OK"
        short = max(0, math.ceil((att_threshold / 100.0) * tot) - att)
        clean_att_records.append({
            "student_id": sid,
            "term_id": tid,
            "total_classes": tot,
            "classes_attended": att,
            "medical_leave_approved": ml,
            "attendance_pct": att_pct,
            "attendance_pct_with_ml": att_pct_ml,
            "attendance_flag": flag,
            "classes_short": short,
        })
    clean_att = pd.DataFrame(clean_att_records)

    # ---- STEP 6: Row-Lineage Reconciliation Assertions ----
    assert raw_marks_count == len(clean_marks) + marks_dups_removed + marks_orphans_quarantined, (
        "Marks lineage mismatch!"
    )
    assert raw_att_count == len(clean_att) + att_dups_removed, (
        "Attendance lineage mismatch!"
    )
    logger.info("Reconciliation PASS | marks: %d -> %d | att: %d -> %d | anomalies=%d | quarantined=%d",
                raw_marks_count, len(clean_marks), raw_att_count, len(clean_att), len(anomalies), len(quarantined))

    # ---- STEP 7: Aggregate Student Term Results (both terms) ----
    all_results = []
    # First compute prev_term overall_pct map for longitudinal delta & risk decline penalty
    prev_pct_map: dict[str, float] = {}
    for term_id in [prev_term, current_term]:
        tm = clean_marks[clean_marks["term_id"] == term_id]
        ta = clean_att[clean_att["term_id"] == term_id]
        agg = tm.groupby("student_id", as_index=False).agg(
            total_marks=("marks_obtained", "sum"),
            absent_subjects=("is_absent", lambda s: int((s == "Y").sum())),
            failed_subjects=("subject_status", lambda s: int((s == "FAIL").sum())),
            dq_warning_count=("dq_flag", lambda s: int((s != "VALID").sum())),
        )
        merged = dim_student.merge(agg, on="student_id", how="inner").merge(ta, on="student_id", how="inner")
        merged["term_id"] = term_id
        merged["max_total"] = 500.0
        merged["overall_pct"] = (merged["total_marks"] / 500.0 * 100.0).round(2)

        term_rows = []
        for _, r in merged.iterrows():
            sid = r["student_id"]
            pct = float(r["overall_pct"])
            abs_c = int(r["absent_subjects"])
            fail_c = int(r["failed_subjects"])
            ap = float(r["attendance_pct"])
            apm = float(r["attendance_pct_with_ml"])
            grade = get_letter_grade(pct, abs_c, fail_c, ap, att_threshold)
            status = get_result_status(pct, abs_c, fail_c, ap, att_threshold)
            status_ml = get_result_status(pct, abs_c, fail_c, apm, att_threshold)
            ml_rec = "Y" if (status == "DETAINED (LOW ATTENDANCE)" and status_ml == "PASS") else "N"
            prev_p = prev_pct_map.get(sid) if term_id == current_term else None
            rscore = compute_risk_score(ap, pct, abs_c, fail_c, prev_p, weights)
            if rscore >= policy["risk_thresholds"]["high_score"] or ap < att_threshold or abs_c > 0 or fail_c > 0:
                rtier = "HIGH"
            elif rscore >= policy["risk_thresholds"]["medium_score"]:
                rtier = "MEDIUM"
            else:
                rtier = "LOW"

            delta_s3 = round(pct - prev_p, 2) if prev_p is not None else np.nan
            term_rows.append({
                "student_id": sid,
                "student_name": r["student_name"],
                "department": r["department"],
                "section": r["section"],
                "faculty_advisor": r["faculty_advisor"],
                "term_id": term_id,
                "total_marks": round(float(r["total_marks"]), 2),
                "max_total": 500.0,
                "overall_pct": pct,
                "prev_term_pct": prev_p if prev_p is not None else np.nan,
                "term_delta_pp": delta_s3,
                "absent_subjects": abs_c,
                "failed_subjects": fail_c,
                "dq_warning_count": int(r["dq_warning_count"]),
                "total_classes": int(r["total_classes"]),
                "classes_attended": int(r["classes_attended"]),
                "medical_leave_approved": int(r["medical_leave_approved"]),
                "classes_short": int(r["classes_short"]),
                "attendance_pct": ap,
                "attendance_pct_with_ml": apm,
                "grade_code": grade,
                "grade_points": get_grade_points(grade),
                "result_status": status,
                "result_status_with_ml": status_ml,
                "ml_recovered_flag": ml_rec,
                "risk_score": rscore,
                "risk_tier": rtier,
            })
            if term_id == prev_term:
                prev_pct_map[sid] = pct

        df_t = pd.DataFrame(term_rows)
        # Tie-aware ranking strictly for eligible PASS students
        df_t["overall_rank"] = np.nan
        df_t["overall_dense_rank"] = np.nan
        df_t["overall_row_num"] = np.nan
        df_t["dept_rank"] = np.nan

        pass_mask = df_t["result_status"] == "PASS"
        passed = df_t[pass_mask].sort_values(
            by=["total_marks", "attendance_pct", "student_id"],
            ascending=[False, False, True],
        ).copy()
        passed["overall_rank"] = passed["total_marks"].rank(method="min", ascending=False).astype(int)
        passed["overall_dense_rank"] = passed["total_marks"].rank(method="dense", ascending=False).astype(int)
        passed["overall_row_num"] = range(1, len(passed) + 1)
        passed["dept_rank"] = passed.groupby("department")["total_marks"].rank(method="min", ascending=False).astype(int)
        for col in ["overall_rank", "overall_dense_rank", "overall_row_num", "dept_rank"]:
            df_t.loc[passed.index, col] = passed[col]

        all_results.append(df_t)

    df_all_results = pd.concat(all_results, ignore_index=True)
    df_current = df_all_results[df_all_results["term_id"] == current_term].copy()
    # Sort current results: PASS by overall_row_num, then non-PASS by attendance DESC
    df_current["_pass_order"] = np.where(df_current["result_status"] == "PASS", 0, 1)
    df_current = df_current.sort_values(
        by=["_pass_order", "overall_row_num", "attendance_pct", "student_id"],
        ascending=[True, True, False, True],
        na_position="last",
    ).drop(columns=["_pass_order"]).reset_index(drop=True)

    low_att = df_current[df_current["attendance_pct"] < att_threshold].sort_values(
        by=["attendance_pct", "student_id"], ascending=[True, True]
    ).reset_index(drop=True)

    # Dimension exports
    dim_exam_term = pd.DataFrame([
        {"term_id": "2025-S3", "academic_year": "2025-26", "semester": "Sem-3",
         "term_start_date": "2025-07-15", "term_end_date": "2025-12-10", "is_current_term": "N"},
        {"term_id": "2026-S4", "academic_year": "2025-26", "semester": "Sem-4",
         "term_start_date": "2026-01-12", "term_end_date": "2026-05-28", "is_current_term": "Y"},
    ])
    dim_grade_scale = pd.DataFrame(policy["grade_scale"])

    # Persist all processed tables
    dim_student.to_csv(os.path.join(out_dir, "dim_student.csv"), index=False)
    dim_subject.to_csv(os.path.join(out_dir, "dim_subject.csv"), index=False)
    dim_exam_term.to_csv(os.path.join(out_dir, "dim_exam_term.csv"), index=False)
    dim_grade_scale.to_csv(os.path.join(out_dir, "dim_grade_scale.csv"), index=False)
    clean_marks.to_csv(os.path.join(out_dir, "merged_subject_performance.csv"), index=False)
    clean_att.to_csv(os.path.join(out_dir, "clean_attendance.csv"), index=False)
    df_all_results.to_csv(os.path.join(out_dir, "student_results_all_terms.csv"), index=False)
    df_current.to_csv(os.path.join(out_dir, "student_summary_results.csv"), index=False)
    low_att.to_csv(os.path.join(out_dir, "low_attendance_list.csv"), index=False)
    pd.DataFrame(anomalies).to_csv(os.path.join(out_dir, "dq_anomaly_log.csv"), index=False)
    pd.DataFrame(quarantined).to_csv(os.path.join(out_dir, "quarantined_records.csv"), index=False)

    # Summary metrics & checksums
    pass_cnt = int((df_current["result_status"] == "PASS").sum())
    det_cnt = int((df_current["result_status"] == "DETAINED (LOW ATTENDANCE)").sum())
    fail_cnt = int((df_current["result_status"] == "FAIL").sum())
    abs_cnt = int((df_current["result_status"] == "FAIL (ABSENT)").sum())
    ml_rec_cnt = int((df_current["ml_recovered_flag"] == "Y").sum())
    acad_pass_cnt = int(((df_current["absent_subjects"] == 0) & (df_current["failed_subjects"] == 0) & (df_current["overall_pct"] >= 40.0)).sum())
    high_risk_cnt = int((df_current["risk_tier"] == "HIGH").sum())
    med_risk_cnt = int((df_current["risk_tier"] == "MEDIUM").sum())
    low_risk_cnt = int((df_current["risk_tier"] == "LOW").sum())

    summary = {
        "run_id": run_id,
        "policy_version": policy["policy_version"],
        "project_owner": policy["project_owner"],
        "roll_number": policy["roll_number"],
        "github_repo": policy["github_repo"],
        "raw_marks_rows": raw_marks_count,
        "clean_marks_rows": len(clean_marks),
        "marks_dups_removed": marks_dups_removed,
        "marks_orphans_quarantined": marks_orphans_quarantined,
        "raw_attendance_rows": raw_att_count,
        "clean_attendance_rows": len(clean_att),
        "att_dups_removed": att_dups_removed,
        "total_anomalies": len(anomalies),
        "total_quarantined": len(quarantined),
        "current_term": current_term,
        "n_students": len(df_current),
        "pass_count": pass_cnt,
        "academic_pass_count": acad_pass_cnt,
        "detained_count": det_cnt,
        "fail_count": fail_cnt,
        "absent_count": abs_cnt,
        "ml_recoverable_count": ml_rec_cnt,
        "low_att_count": len(low_att),
        "eligible_pass_pct": round(pass_cnt / len(df_current) * 100.0, 2),
        "academic_pass_pct": round(acad_pass_cnt / len(df_current) * 100.0, 2),
        "detention_gap_pp": round((acad_pass_cnt - pass_cnt) / len(df_current) * 100.0, 2),
        "ml_pass_pct": round((pass_cnt + ml_rec_cnt) / len(df_current) * 100.0, 2),
        "avg_overall_pct": round(float(df_current["overall_pct"].mean()), 2),
        "sem3_avg_pct": round(float(df_all_results[df_all_results["term_id"] == prev_term]["overall_pct"].mean()), 2),
        "term_growth_pp": round(float(df_current["term_delta_pp"].mean()), 2),
        "avg_attendance_pct": round(float(df_current["attendance_pct"].mean()), 2),
        "high_risk_count": high_risk_cnt,
        "medium_risk_count": med_risk_cnt,
        "low_risk_count": low_risk_cnt,
        "sha256": {
            "raw_student_marks.csv": sha256_file(marks_path),
            "raw_student_attendance.csv": sha256_file(att_path),
            "student_summary_results.csv": sha256_file(os.path.join(out_dir, "student_summary_results.csv")),
            "merged_subject_performance.csv": sha256_file(os.path.join(out_dir, "merged_subject_performance.csv")),
        },
    }
    with open(os.path.join(out_dir, "summary_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    logger.info(
        "Current term (%s): N=%d | PASS=%d (%.1f%%) | DETAINED=%d (ML recoverable=%d) | FAIL=%d | ABSENT=%d",
        current_term, len(df_current), pass_cnt, summary["eligible_pass_pct"],
        det_cnt, ml_rec_cnt, fail_cnt, abs_cnt,
    )
    logger.info("SHA-256 summary_results=%s", summary["sha256"]["student_summary_results.csv"][:16])
    return summary


def main():
    parser = argparse.ArgumentParser(description="Student Performance & Attendance ETL Pipeline")
    parser.add_argument("--data-dir", default="data/raw")
    parser.add_argument("--out-dir", default="data/processed")
    parser.add_argument("--config", default="config/grading_policy.json")
    parser.add_argument("--log-dir", default="logs")
    args = parser.parse_args()
    run_pipeline(args.data_dir, args.out_dir, args.config, args.log_dir)


if __name__ == "__main__":
    main()
