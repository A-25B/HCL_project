-- SQL*Loader Control File: clean_marks.ctl
-- Author: Anuj Kumar Yadav (Roll No: 2500320100244)
OPTIONS (SKIP=1, ERRORS=50)
LOAD DATA
INFILE '../data/processed/merged_subject_performance.csv'
BADFILE 'clean_marks.bad'
DISCARDFILE 'clean_marks.dsc'
APPEND INTO TABLE FACT_SUBJECT_MARKS
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    student_id     CHAR(15),
    subject_code   CHAR(15),
    term_id        CHAR(15),
    internal_marks DECIMAL EXTERNAL,
    external_marks DECIMAL EXTERNAL,
    marks_obtained DECIMAL EXTERNAL,
    is_absent      CHAR(1),
    subject_status CHAR(15),
    dq_flag        CHAR(60),
    exam_date      DATE "YYYY-MM-DD"
)
