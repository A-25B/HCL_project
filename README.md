# Student Performance & Attendance Analytics Warehouse (v2.1)

**Submitted by:** Anuj Kumar Yadav  
**Roll Number:** `2500320100244`  
**Platform:** HCLTech Career Shaper LMS — Data Engineering & BI Capstone  
**Repository:** [https://github.com/A-25B/HCL_project](https://github.com/A-25B/HCL_project)  
**Report PDF:** [`docs/Student_Performance_Warehouse_Report_Anuj_Kumar_Yadav_2500320100244.pdf`](docs/Student_Performance_Warehouse_Report_Anuj_Kumar_Yadav_2500320100244.pdf)

---

## Executive Highlights

| Metric | Value | Note |
|---|---|---|
| **Dataset Scale** | 120 Students &bull; 3 Depts &bull; 2 Terms | `120 × 5 × 2 = 1,200` Verified Exam Rows |
| **Eligible Pass Rate** | **75.0%** (90/120) | Academic Pass: **85.8%** (103/120) |
| **Detention Gap** | **10.83 pp** (13 detained) | **6 recoverable** via medical leave → **80.0%** |
| **Primary Bottleneck** | `CS403` Operating Systems | Avg **64.73** (93.33% pass) vs `CS401` DBMS **72.86** (99.17%) |
| **Term Growth (`LAG`)** | **+1.26 pp** (Sem-3 → Sem-4) | CSE +0.55 pp &bull; ECE +0.41 pp &bull; IT +2.81 pp |
| **Data Quality Audit** | **30 / 30** anomalies resolved | 3 quarantined (`STU999`, `STU998`, `STU155 'ERR'`) |
| **Python ↔ SQL Parity** | **120 / 120** exact match | 0 mismatches across 10 fields &bull; 0 FK violations |
| **Automated Tests** | **20 / 20 PASS** | `tests/test_pipeline.py` (0.011s) |
| **Manual Hand-Check** | **25 / 25 MATCH** | All ties, boundaries, absent tokens & outliers |

---

## Architecture Overview

1. **Raw Sources (`data/raw/`)**: Reproducibly generated (seed=`244`) multi-term CSV feeds (`raw_student_marks.csv` — 1,207 rows, `raw_student_attendance.csv` — 243 rows) with 30 realistic dirty anomalies.
2. **Python ETL CLI (`python/clean_and_merge.py`)**: Strict string typing, `TRIM/UPPER`, deduplication, dead-letter quarantine, exception-safe token parser, externalized `config/grading_policy.json`, SHA-256 checksums, tie-aware merit ranking, medical-leave what-if simulation, and composite risk index.
3. **Oracle 19c/21c Warehouse (`sql/`)**: 9-table Star Schema (4 Dimensions, 3 Facts, 2 Governance), 6 composite indexes, idempotent `MERGE INTO` loads, `PKG_STUDENT_GRADING` PL/SQL package with `PRAGMA AUTONOMOUS_TRANSACTION`, 5 reporting views, and SQL\*Loader `.ctl` files.
4. **Live SQLite Parity (`python/verify_sql_parity.py`)**: Builds `data/warehouse.db` with strict FK checks, recomputes grades/ranks purely in SQL, and proves **120/120 exact parity** with Python.
5. **Statistical Suite & Charts (`python/build_charts_and_dashboard.py`)**: Pearson `r` (with 95% CI), One-Way ANOVA (`η²`), Welch t-test (`Cohen's d`), Paired t-test (`d_z`), 8 publication-grade 240-DPI charts.
6. **Dual BI Delivery**:
   - **Power BI Kit (`powerbi/`)**: 22 DAX measures (`dax_measures.dax`), corporate JSON theme, Star-Schema relationship doc.
   - **Interactive Offline Web BI (`dashboard/index.html`)**: Live Dept/Section slicers, What-If attendance slider (60%–85%), Medical-Leave toggle, clickable scatter drill-down modal, CSV export.

---

## Repository Structure

```text
HCL_project/
├── config/grading_policy.json
├── data/
│   ├── raw/                   # master_students, master_subjects, raw marks & attendance
│   ├── processed/             # 12 clean dimension, fact, audit & summary files
│   └── warehouse.db           # Live SQLite mirror (0 FK violations)
├── logs/etl_run.log
├── python/
│   ├── generate_raw_data.py
│   ├── clean_and_merge.py
│   ├── verify_sql_parity.py
│   ├── build_charts_and_dashboard.py
│   └── build_pdf_report.py
├── sql/
│   ├── 01_ddl_star_schema.sql
│   ├── 02_seed_and_load.sql
│   ├── 03_pkg_student_grading.sql
│   ├── 04_analytical_queries_and_views.sql
│   └── loader/                # clean_marks.ctl, clean_attendance.ctl
├── tests/test_pipeline.py     # 20/20 PASS
├── powerbi/                   # 22 DAX measures, theme JSON, model relationships
├── dashboard/index.html       # Self-contained interactive HTML5/SVG dashboard
└── docs/
    ├── charts/                # 8 high-DPI (240 DPI) figures
    ├── execution_logs/        # SQL parity log, unit tests, 25-row audit, stats JSON
    ├── report.html
    └── Student_Performance_Warehouse_Report_Anuj_Kumar_Yadav_2500320100244.pdf
```

---

## Quick Start

```bash
git clone https://github.com/A-25B/HCL_project.git
cd HCL_project
pip install -r requirements.txt

# 1. Generate raw datasets (deterministic seed=244)
python3 python/generate_raw_data.py --out-dir data/raw --seed 244

# 2. Run parameterized ETL pipeline
python3 python/clean_and_merge.py \
  --data-dir data/raw \
  --out-dir data/processed \
  --config config/grading_policy.json \
  --log-dir logs

# 3. Build SQLite mirror & verify 120/120 Python <-> SQL parity
python3 python/verify_sql_parity.py \
  --processed-dir data/processed \
  --db-path data/warehouse.db \
  --log-out docs/execution_logs/sql_verification_output.txt

# 4. Run 20 automated unit & integration tests
python3 -m unittest discover -s tests -v

# 5. Rebuild charts & interactive offline BI dashboard
python3 python/build_charts_and_dashboard.py

# 6. Open dashboard/index.html in any browser!
```
