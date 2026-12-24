-- =============================================================================
-- 04_analytical_queries_and_views.sql
-- Target RDBMS : Oracle Database 19c / 21c
-- Author       : Anuj Kumar Yadav (Roll No: 2500320100244)
-- Purpose      : 5 BI Reporting Views + 5 Analytical Window-Function Queries
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. FIVE REPORTING VIEWS
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW VW_CLASS_RESULTS AS
SELECT
    r.term_id, r.overall_rank, r.overall_dense_rank, r.overall_row_num, r.dept_rank,
    s.student_id, s.student_name, s.department, s.section,
    r.total_marks, r.overall_pct, r.attendance_pct, r.attendance_pct_with_ml,
    r.grade_code, g.grade_points, r.result_status, r.result_status_with_ml,
    r.ml_recovered_flag, r.risk_score, r.risk_tier
FROM FACT_STUDENT_RESULTS r
JOIN DIM_STUDENT s ON s.student_id = r.student_id
JOIN DIM_GRADE_SCALE g ON g.grade_code = r.grade_code;

CREATE OR REPLACE VIEW VW_DETENTION_ALERT_QUEUE AS
SELECT
    s.student_id, s.student_name, s.department, s.section, s.faculty_advisor,
    a.term_id, a.classes_attended, a.total_classes, a.classes_short,
    a.medical_leave_approved, a.attendance_pct, a.attendance_pct_with_ml,
    r.overall_pct, r.result_status, r.result_status_with_ml, r.ml_recovered_flag
FROM FACT_ATTENDANCE a
JOIN DIM_STUDENT s ON s.student_id = a.student_id
JOIN FACT_STUDENT_RESULTS r ON r.student_id = a.student_id AND r.term_id = a.term_id
WHERE a.attendance_pct < 75.0
ORDER BY a.attendance_pct ASC, s.student_id ASC;

CREATE OR REPLACE VIEW VW_DEPARTMENT_KPI_SUMMARY AS
SELECT
    r.term_id, s.department,
    COUNT(*) AS total_students,
    SUM(CASE WHEN r.result_status = 'PASS' THEN 1 ELSE 0 END) AS pass_cnt,
    ROUND(100.0 * SUM(CASE WHEN r.result_status = 'PASS' THEN 1 ELSE 0 END) / COUNT(*), 2) AS eligible_pass_pct,
    ROUND(100.0 * SUM(CASE WHEN r.result_status_with_ml = 'PASS' THEN 1 ELSE 0 END) / COUNT(*), 2) AS ml_pass_pct,
    ROUND(AVG(r.overall_pct), 2) AS avg_score_pct,
    ROUND(AVG(r.attendance_pct), 2) AS avg_att_pct,
    SUM(CASE WHEN r.attendance_pct < 75.0 THEN 1 ELSE 0 END) AS low_att_cnt
FROM FACT_STUDENT_RESULTS r
JOIN DIM_STUDENT s ON s.student_id = r.student_id
GROUP BY r.term_id, s.department;

CREATE OR REPLACE VIEW VW_SUBJECT_BOTTLENECK_ANALYSIS AS
SELECT
    m.term_id, sub.subject_code, sub.subject_name, sub.subject_lead,
    COUNT(*) AS enrolled_count,
    ROUND(AVG(m.internal_marks), 2) AS avg_internal,
    ROUND(AVG(m.external_marks), 2) AS avg_external,
    ROUND(AVG(m.marks_obtained), 2) AS avg_marks,
    SUM(CASE WHEN m.subject_status = 'PASS' THEN 1 ELSE 0 END) AS pass_cnt,
    SUM(CASE WHEN m.subject_status = 'FAIL' THEN 1 ELSE 0 END) AS fail_cnt,
    SUM(CASE WHEN m.subject_status = 'ABSENT' THEN 1 ELSE 0 END) AS absent_cnt,
    ROUND(100.0 * SUM(CASE WHEN m.subject_status = 'PASS' THEN 1 ELSE 0 END) / COUNT(*), 2) AS pass_rate_pct
FROM FACT_SUBJECT_MARKS m
JOIN DIM_SUBJECT sub ON sub.subject_code = m.subject_code
GROUP BY m.term_id, sub.subject_code, sub.subject_name, sub.subject_lead;

CREATE OR REPLACE VIEW VW_LONGITUDINAL_PROGRESSION AS
WITH term_scores AS (
    SELECT
        r.student_id, s.student_name, s.department, r.term_id, r.overall_pct,
        LAG(r.overall_pct) OVER (PARTITION BY r.student_id ORDER BY r.term_id) AS prev_term_pct
    FROM FACT_STUDENT_RESULTS r
    JOIN DIM_STUDENT s ON s.student_id = r.student_id
)
SELECT
    student_id, student_name, department, term_id,
    prev_term_pct, overall_pct,
    ROUND(overall_pct - prev_term_pct, 2) AS term_growth_pp
FROM term_scores
WHERE prev_term_pct IS NOT NULL;

-- -----------------------------------------------------------------------------
-- 2. KEY ANALYTICAL WINDOW QUERIES (Q1–Q5)
-- -----------------------------------------------------------------------------
-- Q1: Tie-in-rank detector comparing RANK(), DENSE_RANK(), and ROW_NUMBER()
SELECT overall_rank, overall_dense_rank, overall_row_num, student_id,
       student_name, department, total_marks, overall_pct, attendance_pct
FROM VW_CLASS_RESULTS
WHERE term_id = '2026-S4' AND result_status = 'PASS'
ORDER BY overall_row_num
FETCH FIRST 12 ROWS ONLY;

-- Q2: Department summary for current term
SELECT * FROM VW_DEPARTMENT_KPI_SUMMARY WHERE term_id = '2026-S4' ORDER BY department;

-- Q3: Medical-leave what-if recoverable cohort
SELECT student_id, student_name, department, classes_attended, medical_leave_approved,
       attendance_pct AS raw_att, attendance_pct_with_ml AS eff_att, overall_pct,
       result_status, result_status_with_ml
FROM VW_DETENTION_ALERT_QUEUE
WHERE term_id = '2026-S4' AND ml_recovered_flag = 'Y'
ORDER BY attendance_pct DESC;

-- Q4: Subject analytics & bottleneck detector
SELECT * FROM VW_SUBJECT_BOTTLENECK_ANALYSIS WHERE term_id = '2026-S4' ORDER BY subject_code;

-- Q5: Term-over-term growth via LAG()
SELECT department,
       ROUND(AVG(prev_term_pct), 2) AS sem3_avg_pct,
       ROUND(AVG(overall_pct), 2)   AS sem4_avg_pct,
       ROUND(AVG(term_growth_pp), 2) AS avg_growth_pp
FROM VW_LONGITUDINAL_PROGRESSION
GROUP BY department
ORDER BY department;
