-- SQL*Loader Control File: clean_attendance.ctl
-- Author: Anuj Kumar Yadav (Roll No: 2500320100244)
OPTIONS (SKIP=1, ERRORS=50)
LOAD DATA
INFILE '../data/processed/clean_attendance.csv'
BADFILE 'clean_attendance.bad'
DISCARDFILE 'clean_attendance.dsc'
APPEND INTO TABLE FACT_ATTENDANCE
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
TRAILING NULLCOLS
(
    student_id             CHAR(15),
    term_id                CHAR(15),
    total_classes          INTEGER EXTERNAL,
    classes_attended       INTEGER EXTERNAL,
    medical_leave_approved INTEGER EXTERNAL,
    attendance_pct         "ROUND(LEAST(:classes_attended, :total_classes) / :total_classes * 100, 2)",
    attendance_pct_with_ml "ROUND(LEAST(:classes_attended + :medical_leave_approved, :total_classes) / :total_classes * 100, 2)",
    attendance_flag        "CASE WHEN (:classes_attended / :total_classes * 100) < 75 THEN 'LOW_ATTENDANCE' ELSE 'OK' END",
    classes_short          "GREATEST(0, CEIL(0.75 * :total_classes) - LEAST(:classes_attended, :total_classes))"
)
