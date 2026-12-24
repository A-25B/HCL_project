-- =============================================================================
-- 01_ddl_star_schema.sql
-- Target RDBMS : Oracle Database 19c / 21c
-- Project      : Student Performance & Attendance Analytics Warehouse (v2.1)
-- Author       : Anuj Kumar Yadav (Roll No: 2500320100244)
-- Repository   : https://github.com/A-25B/HCL_project
-- Architecture : Enterprise Star Schema (4 Dimensions, 3 Facts, 2 Governance)
-- =============================================================================

-- Optional safe drop block for clean re-deployment (uncomment if rebuilding)
-- BEGIN
--     FOR t IN (SELECT table_name FROM user_tables WHERE table_name IN (
--         'FACT_STUDENT_RESULTS','FACT_SUBJECT_MARKS','FACT_ATTENDANCE',
--         'QUARANTINE_RECORDS','ETL_AUDIT_LOG',
--         'DIM_GRADE_SCALE','DIM_EXAM_TERM','DIM_SUBJECT','DIM_STUDENT')) LOOP
--         EXECUTE IMMEDIATE 'DROP TABLE ' || t.table_name || ' CASCADE CONSTRAINTS PURGE';
--     END LOOP;
-- END;
-- /

-- -----------------------------------------------------------------------------
-- 1. DIMENSION TABLES
-- -----------------------------------------------------------------------------
CREATE TABLE DIM_STUDENT (
    student_id       VARCHAR2(15)   NOT NULL,
    student_name     VARCHAR2(100)  NOT NULL,
    department       VARCHAR2(20)   NOT NULL CHECK (department IN ('CSE','ECE','IT')),
    section          VARCHAR2(5)    NOT NULL CHECK (section IN ('A','B')),
    batch_year       VARCHAR2(10)   NOT NULL,
    faculty_advisor  VARCHAR2(100)  NOT NULL,
    email            VARCHAR2(150)  UNIQUE,
    CONSTRAINT pk_dim_student PRIMARY KEY (student_id)
);

CREATE TABLE DIM_SUBJECT (
    subject_code     VARCHAR2(15)   NOT NULL,
    subject_name     VARCHAR2(100)  NOT NULL,
    max_marks        NUMBER(5,2)    DEFAULT 100 NOT NULL CHECK (max_marks > 0),
    credits          NUMBER(2)      NOT NULL CHECK (credits BETWEEN 1 AND 6),
    subject_lead     VARCHAR2(100)  NOT NULL,
    CONSTRAINT pk_dim_subject PRIMARY KEY (subject_code)
);

CREATE TABLE DIM_EXAM_TERM (
    term_id          VARCHAR2(15)   NOT NULL,
    academic_year    VARCHAR2(15)   NOT NULL,
    semester         VARCHAR2(15)   NOT NULL,
    term_start_date  DATE           NOT NULL,
    term_end_date    DATE           NOT NULL,
    is_current_term  CHAR(1)        DEFAULT 'N' NOT NULL CHECK (is_current_term IN ('Y','N')),
    CONSTRAINT pk_dim_exam_term PRIMARY KEY (term_id),
    CONSTRAINT chk_term_dates CHECK (term_end_date > term_start_date)
);

CREATE TABLE DIM_GRADE_SCALE (
    grade_code       VARCHAR2(4)    NOT NULL,
    min_pct          NUMBER(5,2)    NOT NULL CHECK (min_pct BETWEEN 0 AND 100),
    max_pct          NUMBER(5,2)    NOT NULL CHECK (max_pct BETWEEN 0 AND 100),
    grade_points     NUMBER(2)      NOT NULL CHECK (grade_points BETWEEN 0 AND 10),
    description      VARCHAR2(40)   NOT NULL,
    CONSTRAINT pk_dim_grade_scale PRIMARY KEY (grade_code),
    CONSTRAINT chk_grade_range CHECK (max_pct >= min_pct)
);

-- -----------------------------------------------------------------------------
-- 2. FACT TABLES
-- -----------------------------------------------------------------------------
CREATE TABLE FACT_ATTENDANCE (
    attendance_id           NUMBER GENERATED ALWAYS AS IDENTITY,
    student_id              VARCHAR2(15)  NOT NULL,
    term_id                 VARCHAR2(15)  NOT NULL,
    total_classes           NUMBER(5)     NOT NULL CHECK (total_classes > 0),
    classes_attended        NUMBER(5)     NOT NULL CHECK (classes_attended >= 0),
    medical_leave_approved  NUMBER(3)     DEFAULT 0 NOT NULL CHECK (medical_leave_approved >= 0),
    attendance_pct          NUMBER(5,2)   NOT NULL CHECK (attendance_pct BETWEEN 0 AND 100),
    attendance_pct_with_ml  NUMBER(5,2)   NOT NULL CHECK (attendance_pct_with_ml BETWEEN 0 AND 100),
    attendance_flag         VARCHAR2(20)  NOT NULL CHECK (attendance_flag IN ('OK','LOW_ATTENDANCE')),
    classes_short           NUMBER(5)     DEFAULT 0 NOT NULL CHECK (classes_short >= 0),
    CONSTRAINT pk_fact_attendance PRIMARY KEY (attendance_id),
    CONSTRAINT uk_fact_att_stu_term UNIQUE (student_id, term_id),
    CONSTRAINT chk_att_cap CHECK (classes_attended <= total_classes),
    CONSTRAINT fk_att_student FOREIGN KEY (student_id) REFERENCES DIM_STUDENT(student_id),
    CONSTRAINT fk_att_term    FOREIGN KEY (term_id)    REFERENCES DIM_EXAM_TERM(term_id)
);

CREATE TABLE FACT_SUBJECT_MARKS (
    mark_id          NUMBER GENERATED ALWAYS AS IDENTITY,
    student_id       VARCHAR2(15)   NOT NULL,
    subject_code     VARCHAR2(15)   NOT NULL,
    term_id          VARCHAR2(15)   NOT NULL,
    internal_marks   NUMBER(5,2)    NOT NULL CHECK (internal_marks BETWEEN 0 AND 30),
    external_marks   NUMBER(5,2)    NOT NULL CHECK (external_marks BETWEEN 0 AND 70),
    marks_obtained   NUMBER(5,2)    NOT NULL CHECK (marks_obtained BETWEEN 0 AND 100),
    is_absent        CHAR(1)        DEFAULT 'N' NOT NULL CHECK (is_absent IN ('Y','N')),
    subject_status   VARCHAR2(15)   NOT NULL CHECK (subject_status IN ('PASS','FAIL','ABSENT')),
    dq_flag          VARCHAR2(60)   DEFAULT 'VALID' NOT NULL,
    exam_date        DATE           NOT NULL,
    CONSTRAINT pk_fact_subject_marks PRIMARY KEY (mark_id),
    CONSTRAINT uk_fact_marks_grain UNIQUE (student_id, subject_code, term_id),
    CONSTRAINT fk_marks_student FOREIGN KEY (student_id)   REFERENCES DIM_STUDENT(student_id),
    CONSTRAINT fk_marks_subject FOREIGN KEY (subject_code) REFERENCES DIM_SUBJECT(subject_code),
    CONSTRAINT fk_marks_term    FOREIGN KEY (term_id)      REFERENCES DIM_EXAM_TERM(term_id)
);

CREATE TABLE FACT_STUDENT_RESULTS (
    result_id              NUMBER GENERATED ALWAYS AS IDENTITY,
    student_id             VARCHAR2(15)  NOT NULL,
    term_id                VARCHAR2(15)  NOT NULL,
    grade_code             VARCHAR2(4)   NOT NULL,
    total_marks            NUMBER(6,2)   NOT NULL CHECK (total_marks >= 0),
    max_total              NUMBER(6,2)   DEFAULT 500 NOT NULL,
    overall_pct            NUMBER(5,2)   NOT NULL CHECK (overall_pct BETWEEN 0 AND 100),
    absent_subjects        NUMBER(2)     DEFAULT 0 NOT NULL,
    failed_subjects        NUMBER(2)     DEFAULT 0 NOT NULL,
    dq_warning_count       NUMBER(3)     DEFAULT 0 NOT NULL,
    attendance_pct         NUMBER(5,2)   NOT NULL CHECK (attendance_pct BETWEEN 0 AND 100),
    attendance_pct_with_ml NUMBER(5,2)   NOT NULL CHECK (attendance_pct_with_ml BETWEEN 0 AND 100),
    result_status          VARCHAR2(30)  NOT NULL,
    result_status_with_ml  VARCHAR2(30)  NOT NULL,
    ml_recovered_flag      CHAR(1)       DEFAULT 'N' NOT NULL CHECK (ml_recovered_flag IN ('Y','N')),
    risk_score             NUMBER(5,2)   NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    risk_tier              VARCHAR2(10)  NOT NULL CHECK (risk_tier IN ('LOW','MEDIUM','HIGH')),
    overall_rank           NUMBER(5),
    overall_dense_rank     NUMBER(5),
    overall_row_num        NUMBER(5),
    dept_rank              NUMBER(5),
    processed_at           TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_fact_student_results PRIMARY KEY (result_id),
    CONSTRAINT uk_fact_res_stu_term UNIQUE (student_id, term_id),
    CONSTRAINT fk_res_student FOREIGN KEY (student_id) REFERENCES DIM_STUDENT(student_id),
    CONSTRAINT fk_res_term    FOREIGN KEY (term_id)    REFERENCES DIM_EXAM_TERM(term_id),
    CONSTRAINT fk_res_grade   FOREIGN KEY (grade_code) REFERENCES DIM_GRADE_SCALE(grade_code)
);

-- -----------------------------------------------------------------------------
-- 3. GOVERNANCE & AUDITABILITY TABLES
-- -----------------------------------------------------------------------------
CREATE TABLE ETL_AUDIT_LOG (
    audit_id         NUMBER GENERATED ALWAYS AS IDENTITY,
    run_id           VARCHAR2(40)   NOT NULL,
    stage_name       VARCHAR2(60)   NOT NULL,
    term_id          VARCHAR2(15),
    source_rows      NUMBER(10)     DEFAULT 0 NOT NULL,
    processed_rows   NUMBER(10)     DEFAULT 0 NOT NULL,
    rejected_rows    NUMBER(10)     DEFAULT 0 NOT NULL,
    status           VARCHAR2(20)   NOT NULL CHECK (status IN ('STARTED','PASS','WARN','FAIL')),
    message          VARCHAR2(400),
    logged_at        TIMESTAMP      DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_etl_audit_log PRIMARY KEY (audit_id)
);

CREATE TABLE QUARANTINE_RECORDS (
    quarantine_id    NUMBER GENERATED ALWAYS AS IDENTITY,
    run_id           VARCHAR2(40)   NOT NULL,
    source_table     VARCHAR2(40)   NOT NULL,
    natural_key      VARCHAR2(80)   NOT NULL,
    raw_payload      VARCHAR2(500)  NOT NULL,
    reason           VARCHAR2(200)  NOT NULL,
    quarantined_at   TIMESTAMP      DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_quarantine_records PRIMARY KEY (quarantine_id)
);

-- -----------------------------------------------------------------------------
-- 4. COMPOSITE PERFORMANCE INDEXES (6)
-- -----------------------------------------------------------------------------
CREATE INDEX idx_marks_term_subj       ON FACT_SUBJECT_MARKS (term_id, subject_code, subject_status);
CREATE INDEX idx_marks_student_term    ON FACT_SUBJECT_MARKS (student_id, term_id);
CREATE INDEX idx_att_term_flag         ON FACT_ATTENDANCE (term_id, attendance_flag, attendance_pct);
CREATE INDEX idx_res_term_status_rank  ON FACT_STUDENT_RESULTS (term_id, result_status, overall_rank);
CREATE INDEX idx_res_term_risk         ON FACT_STUDENT_RESULTS (term_id, risk_tier, risk_score DESC);
CREATE INDEX idx_audit_run_stage       ON ETL_AUDIT_LOG (run_id, stage_name, logged_at);
