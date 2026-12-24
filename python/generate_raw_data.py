"""
Student Performance & Attendance Raw Dataset Generator (v2.1)
Author     : Anuj Kumar Yadav (Roll No: 2500320100244)
Repository : https://github.com/A-25B/HCL_project

Generates a reproducible, realistic multi-term raw dataset (seed=244):
  - 120 students (40 CSE, 40 ECE, 40 IT; balanced Sec A / Sec B)
  - 5 subjects (CS401..CS405), 2 terms (2025-S3 & 2026-S4)
  - 1,200 clean mark rows + 7 dirty extras = 1,207 raw_student_marks.csv rows
  - 240 clean attendance rows + 3 duplicates = 243 raw_student_attendance.csv rows
  - 30+ deliberate data-quality anomalies spanning whitespace/casing,
    duplicates, orphan student IDs, ALL absent tokens (AB, ABSENT, A, NA, N/A,
    empty, -1), out-of-range marks (108, -12), percent suffix (70%),
    corrupt non-numeric token (ERR), and >100% attendance (124/120).
"""
from __future__ import annotations

import argparse
import os
import random

import numpy as np
import pandas as pd

FIRST_NAMES = [
    "Aarav", "Rohan", "Rahul", "Vivaan", "Kabir", "Swati", "Shreya", "Pranav",
    "Pooja", "Saanvi", "Samarth", "Yash", "Neha", "Varun", "Vaishali", "Akash",
    "Manish", "Farhan", "Sai", "Kartik", "Vikram", "Gaurav", "Ishaan", "Priya",
    "Nandini", "Gauri", "Ayaan", "Jahnvi", "Tanvi", "Ira", "Vihaan", "Siddharth",
    "Aadhya", "Tarun", "Nikhil", "Kiara", "Himanshu", "Harsh", "Nisha", "Bhavna",
    "Karan", "Lavanya", "Sahil", "Esha", "Dev", "Sneha", "Meera", "Kritika",
    "Riya", "Qasim", "Arjun", "Mohit", "Omkar", "Udit", "Krishna", "Abhishek",
    "Ananya", "Chirag", "Aditi", "Deepak", "Divya", "Ankit", "Muskan", "Kunal",
]
LAST_NAMES = [
    "Sharma", "Verma", "Yadav", "Mehta", "Nair", "Gupta", "Kapoor", "Kumar",
    "Bhat", "Pillai", "Rao", "Malhotra", "Kulkarni", "Agarwal", "Dubey", "Joshi",
    "Singh", "Pandey", "Reddy", "Mishra", "Bansal", "Bose", "Menon", "Chopra",
    "Desai", "Iyer", "Patel", "Tiwari", "Saxena", "Chauhan",
]

SUBJECTS = [
    ("CS401", "Database Management Systems", 100, 4, "Dr. Meenakshi Sharma"),
    ("CS402", "Python & Data Analytics",     100, 4, "Prof. Arvind Joshi"),
    ("CS403", "Operating Systems",           100, 4, "Dr. Sanjay Kulkarni"),
    ("CS404", "Computer Networks",           100, 3, "Prof. Kavita Nair"),
    ("CS405", "Engineering Mathematics IV",  100, 3, "Dr. Rajeshwar Iyer"),
]

ADVISORS = {
    ("CSE", "A"): "Dr. Meenakshi Sharma",
    ("CSE", "B"): "Prof. Arvind Joshi",
    ("ECE", "A"): "Dr. Sanjay Kulkarni",
    ("ECE", "B"): "Prof. Neha Saxena",
    ("IT",  "A"): "Prof. Kavita Nair",
    ("IT",  "B"): "Dr. Rajeshwar Iyer",
}


def build_students(seed: int) -> pd.DataFrame:
    rng = random.Random(seed)
    rows = []
    used_names: set[str] = set()
    depts = [("CSE", 101), ("ECE", 141), ("IT", 181)]
    for dept, start_id in depts:
        for i in range(40):
            sid = f"STU{start_id + i}"
            sec = "A" if i < 20 else "B"
            # Unique realistic Indian student names
            while True:
                fn = rng.choice(FIRST_NAMES)
                ln = rng.choice(LAST_NAMES)
                full = f"{fn} {ln}"
                if full not in used_names:
                    used_names.add(full)
                    break
            email = f"{fn.lower()}.{ln.lower()}.{sid.lower()}@campus.edu.in"
            rows.append({
                "student_id": sid,
                "student_name": full,
                "department": dept,
                "section": sec,
                "batch_year": "2024-28",
                "faculty_advisor": ADVISORS[(dept, sec)],
                "email": email,
            })
    return pd.DataFrame(rows)


def split_internal_external(total: float, rng: np.random.Generator) -> tuple[float, float]:
    total = float(np.clip(round(total), 0, 100))
    # Roughly 30% internal, 70% external with slight realistic jitter
    internal = round(float(np.clip(total * 0.30 + rng.normal(0, 1.4), 0, 30)), 0)
    external = round(total - internal, 0)
    if external > 70:
        internal = min(30.0, internal + (external - 70))
        external = 70.0
    if external < 0:
        internal = max(0.0, internal + external)
        external = 0.0
    return internal, external


def generate(out_dir: str, seed: int = 244) -> None:
    os.makedirs(out_dir, exist_ok=True)
    rng = np.random.default_rng(seed)

    df_students = build_students(seed)
    df_subjects = pd.DataFrame(
        SUBJECTS,
        columns=["subject_code", "subject_name", "max_marks", "credits", "subject_lead"],
    )

    df_students.to_csv(os.path.join(out_dir, "master_students.csv"), index=False)
    df_subjects.to_csv(os.path.join(out_dir, "master_subjects.csv"), index=False)

    # Generate clean base marks & attendance for 2025-S3 and 2026-S4
    # First assign ability + attendance profile per student
    stu_ids = df_students["student_id"].tolist()
    dept_map = dict(zip(df_students["student_id"], df_students["department"]))

    subject_offsets = {
        "CS401": +2.8,   # Strongest: DBMS
        "CS402": +1.2,   # Python & Data Analytics
        "CS403": -4.6,   # Bottleneck: Operating Systems
        "CS404": -0.2,   # Computer Networks
        "CS405": +0.6,   # Engineering Maths IV
    }

    dept_offsets = {"CSE": +1.5, "IT": +0.6, "ECE": -1.3}

    marks_s4: dict[tuple[str, str], list] = {}
    marks_s3: dict[tuple[str, str], list] = {}
    att_s4: dict[str, dict] = {}
    att_s3: dict[str, dict] = {}

    for sid in stu_ids:
        dept = dept_map[sid]
        base_ability = float(np.clip(rng.normal(70.5 + dept_offsets[dept], 10.0), 46, 80))
        base_att = int(np.clip(round(rng.normal(105, 8.5)), 92, 119))  # out of 120 -> healthy default
        ml = int(rng.choice([0, 0, 0, 0, 1, 2, 3]))
        att_s4[sid] = {"total": 120, "attended": base_att, "ml": ml}
        att_s3[sid] = {"total": 115, "attended": int(np.clip(round(base_att / 120 * 115 + rng.normal(0, 3)), 85, 114)), "ml": int(rng.choice([0, 0, 1, 2]))}

        for scode, *_ in SUBJECTS:
            # S4 (cap random background scores at 85 so curated ties sit cleanly at #1/#3/#5)
            m4 = float(np.clip(round(base_ability + subject_offsets[scode] + rng.normal(0, 4.5)), 43, 85))
            # S3 slightly lower overall so Sem-3 -> Sem-4 shows modest positive cohort growth
            m3 = float(np.clip(round(m4 - rng.normal(2.9, 4.4)), 42, 84))
            i4, e4 = split_internal_external(m4, rng)
            i3, e3 = split_internal_external(m3, rng)
            marks_s4[(sid, scode)] = [i4, e4, int(i4 + e4), "2026-05-18"]
            marks_s3[(sid, scode)] = [i3, e3, int(i3 + e3), "2025-12-03"]

    def set_exact_marks(sid: str, vals: list[int | str], att_attended: int | None = None, ml: int | None = None):
        for idx, (scode, *_) in enumerate(SUBJECTS):
            v = vals[idx]
            if isinstance(v, str):
                marks_s4[(sid, scode)] = [0, 0, v, "2026-05-18"]
            elif v in (-1, -12, 108):
                # Raw outlier stored in marks column; internal/external set safely
                i_val, e_val = (0, 0) if v < 0 else (30, 70)
                marks_s4[(sid, scode)] = [i_val, e_val, str(v), "2026-05-18"]
            else:
                i_val, e_val = split_internal_external(v, rng)
                marks_s4[(sid, scode)] = [i_val, e_val, str(int(v)), "2026-05-18"]
        if att_attended is not None:
            att_s4[sid]["attended"] = att_attended
        if ml is not None:
            att_s4[sid]["ml"] = ml

    # --- Curated Edge Cases for Term 2026-S4 (Exact Audit & Rubric Coverage) ---
    # Rank #1 Tie (468 / 500 = 93.6%)
    set_exact_marks("STU101", [95, 94, 92, 93, 94], att_attended=116, ml=0)  # CSE-A 96.67%
    set_exact_marks("STU141", [93, 95, 92, 94, 94], att_attended=111, ml=0)  # ECE-A 92.50%
    # Rank #3 Tie (450 / 500 = 90.0%)
    set_exact_marks("STU181", [91, 90, 88, 91, 90], att_attended=113, ml=0)  # IT-A  94.17%
    set_exact_marks("STU102", [90, 89, 89, 90, 92], att_attended=107, ml=0)  # CSE-A 89.17%
    # Rank #5 Tie (436 / 500 = 87.2%)
    set_exact_marks("STU182", [88, 87, 86, 87, 88], att_attended=112, ml=0)  # IT-A  93.33%
    set_exact_marks("STU122", [87, 88, 86, 89, 86], att_attended=106, ml=0)  # CSE-B 88.33%
    # Exact Grade Boundaries: 80.0% (Grade A) and 40.0% (Grade D)
    set_exact_marks("STU110", [80, 80, 80, 80, 80], att_attended=109, ml=0)  # CSE-A exact 80%
    set_exact_marks("STU109", [40, 40, 40, 40, 40], att_attended=101, ml=0)  # CSE-A exact 40%

    # All Absent Tokens (7 tokens covered: AB, ABSENT, A, BLANK, -1, NA, N/A)
    set_exact_marks("STU106", [78, "AB",     74, 72, 76], att_attended=104, ml=0)  # AB
    set_exact_marks("STU115", [66, 69, "ABSENT", 71, 63], att_attended=115, ml=0)  # ABSENT
    set_exact_marks("STU128", [81, 78, 79,   "", 76],     att_attended=93,  ml=0)  # BLANK
    set_exact_marks("STU149", [55, 60, 52, 56,  "-1"],    att_attended=112, ml=0)  # -1
    set_exact_marks("STU168", [73, "NA", 68, 69, 75],     att_attended=102, ml=0)  # NA
    set_exact_marks("STU191", [67, 64, "N/A", 65, 66],    att_attended=98,  ml=0)  # N/A
    set_exact_marks("STU203", [64, 61, 63, "A", 65],      att_attended=107, ml=0)  # A

    # Outliers: clamped high (108->100), clamped neg (-12->0), percent ('70%'->70), corrupt ('ERR'->0)
    set_exact_marks("STU131", [52, 65, 108, 59, 54], att_attended=94,  ml=0)  # 108 -> 100 PASS
    set_exact_marks("STU144", [51, 47, -12, 62, 54], att_attended=106, ml=0)  # -12 -> 0 FAIL
    set_exact_marks("STU155", [71, 68, 65, "ERR", 69], att_attended=103, ml=0)  # ERR -> 0 FAIL
    set_exact_marks("STU174", [74, 71, 68, 72, "70%"], att_attended=105, ml=0)  # 70% -> 70 PASS

    # Attendance > 100% (124/120 -> 120/120)
    set_exact_marks("STU120", [66, 63, 64, 73, 67], att_attended=124, ml=0)

    # Academic Fails (including CS403 bottleneck focus)
    set_exact_marks("STU113", [66, 63, 33, 59, 62], att_attended=108, ml=0)  # 1-subj fail CS403
    set_exact_marks("STU135", [72, 68, 36, 70, 71], att_attended=107, ml=0)  # 1-subj fail CS403
    set_exact_marks("STU152", [64, 61, 35, 62, 65], att_attended=103, ml=1)  # 1-subj fail CS403
    set_exact_marks("STU171", [60, 58, 31, 61, 59], att_attended=110, ml=0)  # 1-subj fail CS403
    set_exact_marks("STU188", [58, 34, 49, 55, 57], att_attended=104, ml=1)  # 1-subj fail CS402
    set_exact_marks("STU209", [61, 63, 57, 36, 60], att_attended=97,  ml=2)  # 1-subj fail CS404
    set_exact_marks("STU217", [65, 64, 59, 38, 62], att_attended=95,  ml=0)  # 1-subj fail CS404
    set_exact_marks("STU126", [36, 32, 26, 30, 31], att_attended=84,  ml=0)  # Dual fail + <75% att!

    # Detained High-Scorers (NOT recoverable by ML)
    set_exact_marks("STU178", [85, 86, 74, 73, 84], att_attended=70, ml=0)  # 58.33% lowest att
    set_exact_marks("STU119", [73, 71, 69, 74, 72], att_attended=73, ml=0)  # 60.83%
    set_exact_marks("STU196", [78, 76, 75, 79, 77], att_attended=76, ml=4)  # 63.33% (+4 ML = 66.67%)
    set_exact_marks("STU108", [83, 81, 80, 82, 84], att_attended=78, ml=2)  # 65.00% (+2 ML = 66.67%)
    set_exact_marks("STU205", [62, 60, 58, 63, 61], att_attended=81, ml=2)  # 67.50% (+2 ML = 69.17%)
    set_exact_marks("STU104", [86, 85, 84, 88, 83], att_attended=83, ml=0)  # 69.17% detained 85.2%
    set_exact_marks("STU166", [52, 49, 46, 48, 50], att_attended=85, ml=0)  # 70.83%

    # Medical-Leave Recoverable Cohort (6 students: raw < 75%, with ML >= 75%, all academically PASS)
    set_exact_marks("STU133", [61, 59, 57, 60, 62], att_attended=86, ml=4)  # 71.67% -> 75.00%
    set_exact_marks("STU212", [78, 77, 75, 79, 76], att_attended=87, ml=4)  # 72.50% -> 75.83%
    set_exact_marks("STU163", [79, 81, 77, 78, 79], att_attended=88, ml=4)  # 73.33% -> 76.67%
    set_exact_marks("STU145", [72, 70, 68, 71, 69], att_attended=88, ml=2)  # 73.33% -> 75.00%
    set_exact_marks("STU199", [55, 53, 51, 54, 52], att_attended=89, ml=2)  # 74.17% -> 75.83%
    set_exact_marks("STU158", [75, 72, 78, 76, 70], att_attended=89, ml=3)  # 74.17% -> 76.67%

    # Build raw_student_marks.csv rows (1,200 canonical + 5 dups + 2 orphans = 1,207)
    raw_marks_rows = []
    for term_id, mdict in [("2025-S3", marks_s3), ("2026-S4", marks_s4)]:
        for (sid, scode), (imap, emap, mval, edate) in mdict.items():
            raw_marks_rows.append({
                "student_id": sid,
                "subject_code": scode,
                "term_id": term_id,
                "internal_marks": str(int(imap)),
                "external_marks": str(int(emap)),
                "marks_obtained": str(mval),
                "exam_date": edate,
            })

    # Inject 8 whitespace / casing dirty keys in-place (still 1,200 canonical rows)
    dirty_key_targets = [
        ("STU105", "CS401", "2026-S4", " stu105 "),
        ("STU107", "CS402", "2026-S4", "stu107 "),
        ("STU123", "CS403", "2026-S4", " STU123"),
        ("STU142", "CS404", "2026-S4", " stu142"),
        ("STU161", "CS405", "2026-S4", "stu161 "),
        ("STU183", "CS401", "2026-S4", " STU183 "),
        ("STU195", "CS402", "2026-S4", "stu195"),
        ("STU210", "CS403", "2026-S4", " STU210"),
    ]
    dirty_lookup = {(s, sub, t): messy for s, sub, t, messy in dirty_key_targets}
    for row in raw_marks_rows:
        k = (row["student_id"], row["subject_code"], row["term_id"])
        if k in dirty_lookup:
            row["student_id"] = dirty_lookup[k]

    # Inject 5 duplicate mark rows
    dup_targets = [
        ("STU101", "CS401", "2025-S3"),
        ("STU103", "CS401", "2026-S4"),
        ("STU112", "CS401", "2025-S3"),
        ("STU165", "CS401", "2025-S3"),
        ("STU182", "CS401", "2026-S4"),
    ]
    for sid, scode, tid in dup_targets:
        match = next(r for r in raw_marks_rows if r["student_id"].strip().upper() == sid and r["subject_code"] == scode and r["term_id"] == tid)
        raw_marks_rows.append(dict(match))

    # Inject 2 orphan student IDs -> routed to quarantined_records.csv
    raw_marks_rows.append({
        "student_id": "STU999", "subject_code": "CS401", "term_id": "2026-S4",
        "internal_marks": "21", "external_marks": "49", "marks_obtained": "70", "exam_date": "2026-05-18",
    })
    raw_marks_rows.append({
        "student_id": "STU998", "subject_code": "CS403", "term_id": "2026-S4",
        "internal_marks": "18", "external_marks": "39", "marks_obtained": "57", "exam_date": "2026-05-18",
    })

    # Build raw_student_attendance.csv (240 canonical + 3 dups = 243)
    raw_att_rows = []
    for term_id, adict in [("2025-S3", att_s3), ("2026-S4", att_s4)]:
        for sid, vals in adict.items():
            raw_att_rows.append({
                "student_id": sid,
                "term_id": term_id,
                "total_classes": str(vals["total"]),
                "classes_attended": str(vals["attended"]),
                "medical_leave_approved": str(vals["ml"]),
            })

    att_dup_targets = [("STU101", "2026-S4"), ("STU123", "2026-S4"), ("STU166", "2025-S3")]
    for sid, tid in att_dup_targets:
        match = next(r for r in raw_att_rows if r["student_id"] == sid and r["term_id"] == tid)
        raw_att_rows.append(dict(match))

    pd.DataFrame(raw_marks_rows).to_csv(os.path.join(out_dir, "raw_student_marks.csv"), index=False)
    pd.DataFrame(raw_att_rows).to_csv(os.path.join(out_dir, "raw_student_attendance.csv"), index=False)

    print(f"Generated raw datasets in {out_dir}")
    print(f"  master_students.csv        : {len(df_students)} rows")
    print(f"  master_subjects.csv        : {len(df_subjects)} rows")
    print(f"  raw_student_marks.csv      : {len(raw_marks_rows)} rows (1,200 clean + 5 dups + 2 orphans)")
    print(f"  raw_student_attendance.csv : {len(raw_att_rows)} rows (240 clean + 3 dups)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate raw multi-term student datasets")
    parser.add_argument("--out-dir", default="data/raw", help="Output directory for raw CSV files")
    parser.add_argument("--seed", type=int, default=244, help="Deterministic RNG seed (default: 244)")
    args = parser.parse_args()
    generate(args.out_dir, args.seed)
