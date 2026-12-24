"""
Automated Unit & Integration Test Suite (20 Tests)
Author     : Anuj Kumar Yadav (Roll No: 2500320100244)
Repository : https://github.com/A-25B/HCL_project
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import unittest

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "python"))

from clean_and_merge import (  # noqa: E402
    compute_risk_score,
    get_letter_grade,
    get_result_status,
    load_policy,
    parse_mark,
)


class TestStudentPerformancePipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = load_policy(os.path.join(ROOT, "config", "grading_policy.json"))
        cls.absent_tokens = {t.strip().upper() for t in cls.policy["absent_tokens"]}
        cls.proc_dir = os.path.join(ROOT, "data", "processed")
        cls.df_res = pd.read_csv(os.path.join(cls.proc_dir, "student_summary_results.csv"))
        cls.df_all = pd.read_csv(os.path.join(cls.proc_dir, "student_results_all_terms.csv"))
        cls.df_marks = pd.read_csv(os.path.join(cls.proc_dir, "merged_subject_performance.csv"))
        cls.df_att = pd.read_csv(os.path.join(cls.proc_dir, "clean_attendance.csv"))
        cls.df_q = pd.read_csv(os.path.join(cls.proc_dir, "quarantined_records.csv"))
        with open(os.path.join(cls.proc_dir, "summary_metrics.json"), "r", encoding="utf-8") as f:
            cls.summary = json.load(f)

    def test_01_absent_tokens_all_recognized(self):
        for tok in ["AB", "ABSENT", "A", "NA", "N/A", "NONE", "", "-1", "NULL", "  ab  "]:
            mark, is_abs, _, cat = parse_mark(tok, self.absent_tokens)
            self.assertEqual(mark, 0.0)
            self.assertEqual(is_abs, "Y")
            self.assertEqual(cat, "ABSENT")

    def test_02_out_of_range_marks_clamped(self):
        m_hi, abs_hi, _, cat_hi = parse_mark("108", self.absent_tokens)
        m_lo, abs_lo, _, cat_lo = parse_mark("-12", self.absent_tokens)
        self.assertEqual((m_hi, abs_hi, cat_hi), (100.0, "N", "CLAMPED"))
        self.assertEqual((m_lo, abs_lo, cat_lo), (0.0, "N", "CLAMPED"))

    def test_03_percent_suffix_sanitized(self):
        m, is_abs, _, cat = parse_mark("70%", self.absent_tokens)
        self.assertEqual((m, is_abs, cat), (70.0, "N", "SANITIZED"))

    def test_04_corrupt_non_numeric_safe(self):
        m, is_abs, _, cat = parse_mark("ERR", self.absent_tokens)
        self.assertEqual((m, is_abs, cat), (0.0, "N", "INVALID_TOKEN"))

    def test_05_grade_boundaries(self):
        self.assertEqual(get_letter_grade(90.0, 0, 0, 80.0, 75.0), "A+")
        self.assertEqual(get_letter_grade(80.0, 0, 0, 80.0, 75.0), "A")
        self.assertEqual(get_letter_grade(70.0, 0, 0, 80.0, 75.0), "B+")
        self.assertEqual(get_letter_grade(60.0, 0, 0, 80.0, 75.0), "B")
        self.assertEqual(get_letter_grade(50.0, 0, 0, 80.0, 75.0), "C")
        self.assertEqual(get_letter_grade(40.0, 0, 0, 80.0, 75.0), "D")
        self.assertEqual(get_letter_grade(39.9, 0, 0, 80.0, 75.0), "F")

    def test_06_single_subject_fail_overrides_high_avg(self):
        self.assertEqual(get_result_status(82.0, 0, 1, 95.0, 75.0), "FAIL")
        self.assertEqual(get_letter_grade(82.0, 0, 1, 95.0, 75.0), "F")

    def test_07_absent_overrides_high_avg(self):
        self.assertEqual(get_result_status(85.0, 1, 0, 95.0, 75.0), "FAIL (ABSENT)")
        self.assertEqual(get_letter_grade(85.0, 1, 0, 95.0, 75.0), "F")

    def test_08_low_attendance_detains_passing_student(self):
        self.assertEqual(get_result_status(85.0, 0, 0, 74.99, 75.0), "DETAINED (LOW ATTENDANCE)")
        self.assertEqual(get_letter_grade(85.0, 0, 0, 74.99, 75.0), "F")

    def test_09_row_lineage_reconciliation(self):
        self.assertEqual(
            self.summary["raw_marks_rows"],
            self.summary["clean_marks_rows"] + self.summary["marks_dups_removed"] + self.summary["marks_orphans_quarantined"],
        )
        self.assertEqual(
            self.summary["raw_attendance_rows"],
            self.summary["clean_attendance_rows"] + self.summary["att_dups_removed"],
        )

    def test_10_exact_student_and_subject_cardinality(self):
        self.assertEqual(len(self.df_res), 120)
        self.assertEqual(len(self.df_all), 240)
        self.assertEqual(len(self.df_marks), 1200)
        self.assertEqual(len(self.df_att), 240)

    def test_11_no_duplicates_remain(self):
        self.assertEqual(int(self.df_marks.duplicated(["student_id", "subject_code", "term_id"]).sum()), 0)
        self.assertEqual(int(self.df_att.duplicated(["student_id", "term_id"]).sum()), 0)

    def test_12_no_whitespace_or_lowercase_keys(self):
        for col in ["student_id", "subject_code", "term_id"]:
            self.assertTrue((self.df_marks[col] == self.df_marks[col].str.strip().str.upper()).all())

    def test_13_attendance_capped_at_100(self):
        self.assertTrue((self.df_att["classes_attended"] <= self.df_att["total_classes"]).all())
        self.assertTrue((self.df_att["attendance_pct"] <= 100.0).all())
        row_120 = self.df_att[(self.df_att["student_id"] == "STU120") & (self.df_att["term_id"] == "2026-S4")].iloc[0]
        self.assertEqual(float(row_120["attendance_pct"]), 100.0)

    def test_14_orphans_and_corrupt_token_quarantined(self):
        keys = set(self.df_q["natural_key"])
        self.assertIn("STU999|CS401|2026-S4", keys)
        self.assertIn("STU998|CS403|2026-S4", keys)
        self.assertIn("STU155|CS404|2026-S4", keys)

    def test_15_tie_ranks_competition_vs_dense(self):
        passed = self.df_res[self.df_res["result_status"] == "PASS"].sort_values("overall_row_num")
        top6 = passed.head(6)
        self.assertEqual(top6["overall_rank"].astype(int).tolist(), [1, 1, 3, 3, 5, 5])
        self.assertEqual(top6["overall_dense_rank"].astype(int).tolist(), [1, 1, 2, 2, 3, 3])

    def test_16_medical_leave_recovery_flag(self):
        rec = self.df_res[self.df_res["ml_recovered_flag"] == "Y"]
        self.assertEqual(len(rec), 6)
        self.assertTrue((rec["attendance_pct"] < 75.0).all())
        self.assertTrue((rec["attendance_pct_with_ml"] >= 75.0).all())
        self.assertTrue((rec["result_status_with_ml"] == "PASS").all())

    def test_17_risk_score_bounds_and_tiers(self):
        self.assertTrue(((self.df_res["risk_score"] >= 0) & (self.df_res["risk_score"] <= 100)).all())
        self.assertTrue(set(self.df_res["risk_tier"].unique()).issubset({"LOW", "MEDIUM", "HIGH"}))
        s = compute_risk_score(50.0, 30.0, 1, 2, 60.0, self.policy["risk_weights"])
        self.assertGreaterEqual(s, 55.0)
        self.assertLessEqual(s, 100.0)

    def test_18_sqlite_warehouse_fk_and_row_count(self):
        db_path = os.path.join(ROOT, "data", "warehouse.db")
        self.assertTrue(os.path.exists(db_path))
        conn = sqlite3.connect(db_path)
        fk_err = conn.execute("PRAGMA foreign_key_check;").fetchall()
        cnt = conn.execute("SELECT COUNT(*) FROM FACT_SUBJECT_MARKS").fetchone()[0]
        conn.close()
        self.assertEqual(len(fk_err), 0)
        self.assertEqual(cnt, 1200)

    def test_19_sha256_checksums_present(self):
        self.assertIn("sha256", self.summary)
        for fname in ["raw_student_marks.csv", "raw_student_attendance.csv", "student_summary_results.csv"]:
            digest = self.summary["sha256"][fname]
            self.assertEqual(len(digest), 64)

    def test_20_exact_department_balance_and_no_null_grades(self):
        dept_counts = self.df_res["department"].value_counts().to_dict()
        self.assertEqual(dept_counts, {"CSE": 40, "ECE": 40, "IT": 40})
        self.assertEqual(int(self.df_res["grade_code"].isna().sum()), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
