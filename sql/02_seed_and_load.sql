-- =============================================================================
-- 02_seed_and_load.sql
-- Target RDBMS : Oracle Database 19c / 21c
-- Project      : Student Performance & Attendance Analytics Warehouse (v2.1)
-- Author       : Anuj Kumar Yadav (Roll No: 2500320100244)
-- Purpose      : Idempotent MERGE INTO dimension seeds, External Table defs,
--                and safe LEAST()-clamped fact ingestion.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. IDEMPOTENT DIMENSION SEEDS (MERGE prevents ORA-00001 on re-runs)
-- -----------------------------------------------------------------------------
MERGE INTO DIM_EXAM_TERM tgt
USING (
    SELECT '2025-S3' AS term_id, '2025-26' AS academic_year, 'Sem-3' AS semester,
           DATE '2025-07-15' AS term_start_date, DATE '2025-12-10' AS term_end_date, 'N' AS is_current_term FROM dual
    UNION ALL
    SELECT '2026-S4', '2025-26', 'Sem-4',
           DATE '2026-01-12', DATE '2026-05-28', 'Y' FROM dual
) src
ON (tgt.term_id = src.term_id)
WHEN MATCHED THEN UPDATE SET
    tgt.academic_year   = src.academic_year,
    tgt.semester        = src.semester,
    tgt.term_start_date = src.term_start_date,
    tgt.term_end_date   = src.term_end_date,
    tgt.is_current_term = src.is_current_term
WHEN NOT MATCHED THEN INSERT (term_id, academic_year, semester, term_start_date, term_end_date, is_current_term)
VALUES (src.term_id, src.academic_year, src.semester, src.term_start_date, src.term_end_date, src.is_current_term);

MERGE INTO DIM_GRADE_SCALE tgt
USING (
    SELECT 'A+' AS grade_code, 90.00 AS min_pct, 100.00 AS max_pct, 10 AS grade_points, 'Outstanding'   AS description FROM dual UNION ALL
    SELECT 'A',  80.00, 89.99, 9,  'Excellent'      FROM dual UNION ALL
    SELECT 'B+', 70.00, 79.99, 8,  'Very Good'      FROM dual UNION ALL
    SELECT 'B',  60.00, 69.99, 7,  'Good'           FROM dual UNION ALL
    SELECT 'C',  50.00, 59.99, 6,  'Above Average'  FROM dual UNION ALL
    SELECT 'D',  40.00, 49.99, 5,  'Pass'           FROM dual UNION ALL
    SELECT 'F',   0.00, 39.99, 0,  'Fail / Detained' FROM dual
) src
ON (tgt.grade_code = src.grade_code)
WHEN MATCHED THEN UPDATE SET
    tgt.min_pct = src.min_pct, tgt.max_pct = src.max_pct,
    tgt.grade_points = src.grade_points, tgt.description = src.description
WHEN NOT MATCHED THEN INSERT (grade_code, min_pct, max_pct, grade_points, description)
VALUES (src.grade_code, src.min_pct, src.max_pct, src.grade_points, src.description);

MERGE INTO DIM_SUBJECT tgt
USING (
    SELECT 'CS401' AS subject_code, 'Database Management Systems'   AS subject_name, 100 AS max_marks, 4 AS credits, 'Dr. Meenakshi Sharma' AS subject_lead FROM dual UNION ALL
    SELECT 'CS402', 'Python & Data Analytics',       100, 4, 'Prof. Arvind Joshi'     FROM dual UNION ALL
    SELECT 'CS403', 'Operating Systems',             100, 4, 'Dr. Sanjay Kulkarni'    FROM dual UNION ALL
    SELECT 'CS404', 'Computer Networks',             100, 3, 'Prof. Kavita Nair'      FROM dual UNION ALL
    SELECT 'CS405', 'Engineering Mathematics IV',    100, 3, 'Dr. Rajeshwar Iyer'     FROM dual
) src
ON (tgt.subject_code = src.subject_code)
WHEN MATCHED THEN UPDATE SET
    tgt.subject_name = src.subject_name, tgt.max_marks = src.max_marks,
    tgt.credits = src.credits, tgt.subject_lead = src.subject_lead
WHEN NOT MATCHED THEN INSERT (subject_code, subject_name, max_marks, credits, subject_lead)
VALUES (src.subject_code, src.subject_name, src.max_marks, src.credits, src.subject_lead);

-- -----------------------------------------------------------------------------
-- 2. EXTERNAL TABLE DEFINITIONS (Point Oracle Directory ETL_DATA_DIR to data/processed/)
-- -----------------------------------------------------------------------------
CREATE TABLE EXT_CLEAN_MARKS (
    student_id     VARCHAR2(15),
    subject_code   VARCHAR2(15),
    term_id        VARCHAR2(15),
    internal_marks NUMBER(5,2),
    external_marks NUMBER(5,2),
    marks_obtained NUMBER(5,2),
    is_absent      CHAR(1),
    subject_status VARCHAR2(15),
    dq_flag        VARCHAR2(60),
    exam_date      VARCHAR2(10)
)
ORGANIZATION EXTERNAL (
    TYPE ORACLE_LOADER
    DEFAULT DIRECTORY ETL_DATA_DIR
    ACCESS PARAMETERS (
        RECORDS DELIMITED BY NEWLINE
        SKIP 1
        FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
        MISSING FIELD VALUES ARE NULL
    )
    LOCATION ('merged_subject_performance.csv')
)
REJECT LIMIT UNLIMITED;

CREATE TABLE EXT_CLEAN_ATTENDANCE (
    student_id             VARCHAR2(15),
    term_id                VARCHAR2(15),
    total_classes          NUMBER(5),
    classes_attended       NUMBER(5),
    medical_leave_approved NUMBER(3)
)
ORGANIZATION EXTERNAL (
    TYPE ORACLE_LOADER
    DEFAULT DIRECTORY ETL_DATA_DIR
    ACCESS PARAMETERS (
        RECORDS DELIMITED BY NEWLINE
        SKIP 1
        FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
        MISSING FIELD VALUES ARE NULL
    )
    LOCATION ('clean_attendance.csv')
)
REJECT LIMIT UNLIMITED;

-- -----------------------------------------------------------------------------
-- 3. IDEMPOTENT FACT LOADS WITH CONSISTENT LEAST() ATTENDANCE CLAMPING
-- -----------------------------------------------------------------------------
MERGE INTO FACT_ATTENDANCE tgt
USING (
    SELECT
        student_id,
        term_id,
        total_classes,
        LEAST(GREATEST(classes_attended, 0), total_classes) AS clamped_att,
        NVL(medical_leave_approved, 0) AS ml,
        ROUND(LEAST(GREATEST(classes_attended, 0), total_classes) / total_classes * 100, 2) AS att_pct,
        ROUND(LEAST(GREATEST(classes_attended, 0) + NVL(medical_leave_approved, 0), total_classes) / total_classes * 100, 2) AS att_pct_ml,
        CASE
            WHEN ROUND(LEAST(GREATEST(classes_attended, 0), total_classes) / total_classes * 100, 2) < 75.0
            THEN 'LOW_ATTENDANCE' ELSE 'OK'
        END AS att_flag,
        GREATEST(0, CEIL(0.75 * total_classes) - LEAST(GREATEST(classes_attended, 0), total_classes)) AS cls_short
    FROM EXT_CLEAN_ATTENDANCE
) src
ON (tgt.student_id = src.student_id AND tgt.term_id = src.term_id)
WHEN MATCHED THEN UPDATE SET
    tgt.total_classes = src.total_classes,
    tgt.classes_attended = src.clamped_att,
    tgt.medical_leave_approved = src.ml,
    tgt.attendance_pct = src.att_pct,
    tgt.attendance_pct_with_ml = src.att_pct_ml,
    tgt.attendance_flag = src.att_flag,
    tgt.classes_short = src.cls_short
WHEN NOT MATCHED THEN INSERT (
    student_id, term_id, total_classes, classes_attended, medical_leave_approved,
    attendance_pct, attendance_pct_with_ml, attendance_flag, classes_short
) VALUES (
    src.student_id, src.term_id, src.total_classes, src.clamped_att, src.ml,
    src.att_pct, src.att_pct_ml, src.att_flag, src.cls_short
);

COMMIT;
