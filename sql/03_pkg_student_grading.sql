-- =============================================================================
-- 03_pkg_student_grading.sql
-- Target RDBMS : Oracle Database 19c / 21c
-- Author       : Anuj Kumar Yadav (Roll No: 2500320100244)
-- Purpose      : Enterprise PL/SQL Package with Autonomous Transaction Audit
--                Logging, Deterministic Grade & Risk Engines, Set-Based Merge,
--                Tie-Aware Ranking, and Full Exception Handling.
-- =============================================================================

CREATE OR REPLACE PACKAGE PKG_STUDENT_GRADING AS
    FUNCTION FN_GET_LETTER_GRADE (
        p_overall_pct     IN NUMBER,
        p_absent_cnt      IN NUMBER,
        p_fail_cnt        IN NUMBER,
        p_attendance_pct  IN NUMBER,
        p_att_threshold   IN NUMBER DEFAULT 75.0
    ) RETURN VARCHAR2 DETERMINISTIC;

    FUNCTION FN_GET_RESULT_STATUS (
        p_overall_pct     IN NUMBER,
        p_absent_cnt      IN NUMBER,
        p_fail_cnt        IN NUMBER,
        p_attendance_pct  IN NUMBER,
        p_att_threshold   IN NUMBER DEFAULT 75.0
    ) RETURN VARCHAR2 DETERMINISTIC;

    FUNCTION FN_RISK_SCORE (
        p_att_pct         IN NUMBER,
        p_overall_pct     IN NUMBER,
        p_absent_cnt      IN NUMBER,
        p_fail_cnt        IN NUMBER,
        p_prev_pct        IN NUMBER DEFAULT NULL
    ) RETURN NUMBER DETERMINISTIC;

    PROCEDURE LOG_AUDIT (
        p_run_id          IN VARCHAR2,
        p_stage_name      IN VARCHAR2,
        p_term_id         IN VARCHAR2,
        p_source_rows     IN NUMBER,
        p_processed_rows  IN NUMBER,
        p_rejected_rows   IN NUMBER,
        p_status          IN VARCHAR2,
        p_message         IN VARCHAR2
    );

    PROCEDURE PROC_CALCULATE_TERM_RESULTS (
        p_term_id         IN VARCHAR2,
        p_att_threshold   IN NUMBER DEFAULT 75.0
    );
END PKG_STUDENT_GRADING;
/

CREATE OR REPLACE PACKAGE BODY PKG_STUDENT_GRADING AS

    FUNCTION FN_GET_LETTER_GRADE (
        p_overall_pct     IN NUMBER,
        p_absent_cnt      IN NUMBER,
        p_fail_cnt        IN NUMBER,
        p_attendance_pct  IN NUMBER,
        p_att_threshold   IN NUMBER DEFAULT 75.0
    ) RETURN VARCHAR2 DETERMINISTIC IS
    BEGIN
        IF p_absent_cnt > 0 OR p_fail_cnt > 0 OR p_overall_pct < 40.0 THEN
            RETURN 'F';
        END IF;
        IF p_attendance_pct < p_att_threshold THEN
            RETURN 'F';
        END IF;
        IF    p_overall_pct >= 90.0 THEN RETURN 'A+';
        ELSIF p_overall_pct >= 80.0 THEN RETURN 'A';
        ELSIF p_overall_pct >= 70.0 THEN RETURN 'B+';
        ELSIF p_overall_pct >= 60.0 THEN RETURN 'B';
        ELSIF p_overall_pct >= 50.0 THEN RETURN 'C';
        ELSIF p_overall_pct >= 40.0 THEN RETURN 'D';
        ELSE RETURN 'F';
        END IF;
    END FN_GET_LETTER_GRADE;

    FUNCTION FN_GET_RESULT_STATUS (
        p_overall_pct     IN NUMBER,
        p_absent_cnt      IN NUMBER,
        p_fail_cnt        IN NUMBER,
        p_attendance_pct  IN NUMBER,
        p_att_threshold   IN NUMBER DEFAULT 75.0
    ) RETURN VARCHAR2 DETERMINISTIC IS
    BEGIN
        IF p_absent_cnt > 0 THEN
            RETURN 'FAIL (ABSENT)';
        ELSIF p_fail_cnt > 0 OR p_overall_pct < 40.0 THEN
            RETURN 'FAIL';
        ELSIF p_attendance_pct < p_att_threshold THEN
            RETURN 'DETAINED (LOW ATTENDANCE)';
        ELSE
            RETURN 'PASS';
        END IF;
    END FN_GET_RESULT_STATUS;

    FUNCTION FN_RISK_SCORE (
        p_att_pct         IN NUMBER,
        p_overall_pct     IN NUMBER,
        p_absent_cnt      IN NUMBER,
        p_fail_cnt        IN NUMBER,
        p_prev_pct        IN NUMBER DEFAULT NULL
    ) RETURN NUMBER DETERMINISTIC IS
        v_att_gap      NUMBER;
        v_acad_gap     NUMBER;
        v_fail_pen     NUMBER;
        v_decline_pen  NUMBER;
        v_score        NUMBER;
    BEGIN
        v_att_gap     := LEAST(100, GREATEST(0, (85 - p_att_pct) * (100 / 30)));
        v_acad_gap    := LEAST(100, GREATEST(0, (70 - p_overall_pct) * (100 / 40)));
        v_fail_pen    := CASE WHEN (p_absent_cnt + p_fail_cnt) > 0
                              THEN LEAST(100, (p_absent_cnt + p_fail_cnt) * 50)
                              ELSE 0 END;
        v_decline_pen := CASE WHEN p_prev_pct IS NOT NULL AND p_overall_pct < p_prev_pct
                              THEN LEAST(100, (p_prev_pct - p_overall_pct) * 5)
                              ELSE 0 END;
        v_score := ROUND(
            0.40 * v_att_gap +
            0.35 * v_acad_gap +
            0.15 * v_fail_pen +
            0.10 * v_decline_pen, 2
        );
        RETURN LEAST(100, GREATEST(0, v_score));
    END FN_RISK_SCORE;

    PROCEDURE LOG_AUDIT (
        p_run_id          IN VARCHAR2,
        p_stage_name      IN VARCHAR2,
        p_term_id         IN VARCHAR2,
        p_source_rows     IN NUMBER,
        p_processed_rows  IN NUMBER,
        p_rejected_rows   IN NUMBER,
        p_status          IN VARCHAR2,
        p_message         IN VARCHAR2
    ) IS
        PRAGMA AUTONOMOUS_TRANSACTION;
    BEGIN
        INSERT INTO ETL_AUDIT_LOG (
            run_id, stage_name, term_id, source_rows,
            processed_rows, rejected_rows, status, message
        ) VALUES (
            p_run_id, p_stage_name, p_term_id, p_source_rows,
            p_processed_rows, p_rejected_rows, p_status, SUBSTR(p_message, 1, 400)
        );
        COMMIT;
    END LOG_AUDIT;

    PROCEDURE PROC_CALCULATE_TERM_RESULTS (
        p_term_id         IN VARCHAR2,
        p_att_threshold   IN NUMBER DEFAULT 75.0
    ) IS
        v_run_id    VARCHAR2(40) := 'ORA-' || TO_CHAR(SYSTIMESTAMP, 'YYYYMMDD-HH24MISS');
        v_row_cnt   NUMBER := 0;
    BEGIN
        LOG_AUDIT(v_run_id, 'PROC_CALC_START', p_term_id, 0, 0, 0, 'STARTED',
                  'Starting set-based term grading with att_threshold=' || p_att_threshold);

        MERGE INTO FACT_STUDENT_RESULTS tgt
        USING (
            WITH stu_agg AS (
                SELECT
                    m.student_id,
                    m.term_id,
                    s.department,
                    SUM(m.marks_obtained) AS total_marks,
                    500 AS max_total,
                    ROUND(SUM(m.marks_obtained) / 500 * 100, 2) AS overall_pct,
                    SUM(CASE WHEN m.is_absent = 'Y' THEN 1 ELSE 0 END) AS absent_cnt,
                    SUM(CASE WHEN m.is_absent = 'N' AND m.marks_obtained < 40 THEN 1 ELSE 0 END) AS fail_cnt,
                    SUM(CASE WHEN m.dq_flag <> 'VALID' THEN 1 ELSE 0 END) AS dq_cnt,
                    a.attendance_pct,
                    a.attendance_pct_with_ml
                FROM FACT_SUBJECT_MARKS m
                JOIN DIM_STUDENT s ON s.student_id = m.student_id
                JOIN FACT_ATTENDANCE a ON a.student_id = m.student_id AND a.term_id = m.term_id
                WHERE m.term_id = p_term_id
                GROUP BY m.student_id, m.term_id, s.department, a.attendance_pct, a.attendance_pct_with_ml
            ),
            scored AS (
                SELECT
                    sa.*,
                    PKG_STUDENT_GRADING.FN_GET_LETTER_GRADE(sa.overall_pct, sa.absent_cnt, sa.fail_cnt, sa.attendance_pct, p_att_threshold) AS grade_code,
                    PKG_STUDENT_GRADING.FN_GET_RESULT_STATUS(sa.overall_pct, sa.absent_cnt, sa.fail_cnt, sa.attendance_pct, p_att_threshold) AS result_status,
                    PKG_STUDENT_GRADING.FN_GET_RESULT_STATUS(sa.overall_pct, sa.absent_cnt, sa.fail_cnt, sa.attendance_pct_with_ml, p_att_threshold) AS result_status_with_ml,
                    PKG_STUDENT_GRADING.FN_RISK_SCORE(sa.attendance_pct, sa.overall_pct, sa.absent_cnt, sa.fail_cnt, NULL) AS risk_score
                FROM stu_agg sa
            )
            SELECT
                sc.*,
                CASE WHEN sc.result_status = 'DETAINED (LOW ATTENDANCE)' AND sc.result_status_with_ml = 'PASS'
                     THEN 'Y' ELSE 'N' END AS ml_recovered_flag,
                CASE WHEN sc.risk_score >= 55 OR sc.attendance_pct < p_att_threshold OR sc.absent_cnt > 0 OR sc.fail_cnt > 0
                     THEN 'HIGH'
                     WHEN sc.risk_score >= 25 THEN 'MEDIUM'
                     ELSE 'LOW' END AS risk_tier,
                CASE WHEN sc.result_status = 'PASS'
                     THEN RANK() OVER (PARTITION BY CASE WHEN sc.result_status='PASS' THEN 1 ELSE 0 END ORDER BY sc.total_marks DESC)
                END AS overall_rank,
                CASE WHEN sc.result_status = 'PASS'
                     THEN DENSE_RANK() OVER (PARTITION BY CASE WHEN sc.result_status='PASS' THEN 1 ELSE 0 END ORDER BY sc.total_marks DESC)
                END AS overall_dense_rank,
                CASE WHEN sc.result_status = 'PASS'
                     THEN ROW_NUMBER() OVER (PARTITION BY CASE WHEN sc.result_status='PASS' THEN 1 ELSE 0 END ORDER BY sc.total_marks DESC, sc.attendance_pct DESC, sc.student_id ASC)
                END AS overall_row_num,
                CASE WHEN sc.result_status = 'PASS'
                     THEN RANK() OVER (PARTITION BY sc.department, CASE WHEN sc.result_status='PASS' THEN 1 ELSE 0 END ORDER BY sc.total_marks DESC)
                END AS dept_rank
            FROM scored sc
        ) src
        ON (tgt.student_id = src.student_id AND tgt.term_id = src.term_id)
        WHEN MATCHED THEN UPDATE SET
            tgt.grade_code = src.grade_code,
            tgt.total_marks = src.total_marks,
            tgt.overall_pct = src.overall_pct,
            tgt.absent_subjects = src.absent_cnt,
            tgt.failed_subjects = src.fail_cnt,
            tgt.dq_warning_count = src.dq_cnt,
            tgt.attendance_pct = src.attendance_pct,
            tgt.attendance_pct_with_ml = src.attendance_pct_with_ml,
            tgt.result_status = src.result_status,
            tgt.result_status_with_ml = src.result_status_with_ml,
            tgt.ml_recovered_flag = src.ml_recovered_flag,
            tgt.risk_score = src.risk_score,
            tgt.risk_tier = src.risk_tier,
            tgt.overall_rank = src.overall_rank,
            tgt.overall_dense_rank = src.overall_dense_rank,
            tgt.overall_row_num = src.overall_row_num,
            tgt.dept_rank = src.dept_rank,
            tgt.processed_at = SYSTIMESTAMP
        WHEN NOT MATCHED THEN INSERT (
            student_id, term_id, grade_code, total_marks, max_total, overall_pct,
            absent_subjects, failed_subjects, dq_warning_count, attendance_pct,
            attendance_pct_with_ml, result_status, result_status_with_ml,
            ml_recovered_flag, risk_score, risk_tier,
            overall_rank, overall_dense_rank, overall_row_num, dept_rank
        ) VALUES (
            src.student_id, src.term_id, src.grade_code, src.total_marks, src.max_total, src.overall_pct,
            src.absent_cnt, src.fail_cnt, src.dq_cnt, src.attendance_pct,
            src.attendance_pct_with_ml, src.result_status, src.result_status_with_ml,
            src.ml_recovered_flag, src.risk_score, src.risk_tier,
            src.overall_rank, src.overall_dense_rank, src.overall_row_num, src.dept_rank
        );

        v_row_cnt := SQL%ROWCOUNT;
        COMMIT;
        LOG_AUDIT(v_run_id, 'PROC_CALC_COMPLETE', p_term_id, v_row_cnt, v_row_cnt, 0, 'PASS',
                  'Term results merged successfully with tie-aware ranks.');
    EXCEPTION
        WHEN OTHERS THEN
            ROLLBACK;
            LOG_AUDIT(v_run_id, 'PROC_CALC_ERROR', p_term_id, 0, 0, 0, 'FAIL', SQLERRM);
            RAISE;
    END PROC_CALCULATE_TERM_RESULTS;

END PKG_STUDENT_GRADING;
/
