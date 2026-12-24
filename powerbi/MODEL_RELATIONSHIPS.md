# Power BI Star-Schema Model Relationships

**Author:** Anuj Kumar Yadav (`2500320100244`)  
**Repository:** https://github.com/A-25B/HCL_project

## Table Cardinality & Filter Direction

| From Table (One) | Column | To Table (Many) | Column | Cardinality | Cross-Filter |
|---|---|---|---|---|---|
| `dim_student` | `student_id` | `student_summary_results` | `student_id` | 1 : 1 / 1 : * | Single |
| `dim_student` | `student_id` | `student_results_all_terms` | `student_id` | 1 : * | Single |
| `dim_student` | `student_id` | `merged_subject_performance` | `student_id` | 1 : * | Single |
| `dim_student` | `student_id` | `low_attendance_list` | `student_id` | 1 : 1 | Single |
| `dim_subject` | `subject_code` | `merged_subject_performance` | `subject_code` | 1 : * | Single |
| `dim_exam_term` | `term_id` | `student_results_all_terms` | `term_id` | 1 : * | Single |
| `dim_exam_term` | `term_id` | `merged_subject_performance` | `term_id` | 1 : * | Single |
| `dim_grade_scale` | `grade_code` | `student_summary_results` | `grade_code` | 1 : * | Single |

## Recommended Slicers & What-If Setup
1. **Department** (`dim_student[department]`) — CSE, ECE, IT
2. **Section** (`dim_student[section]`) — A, B
3. **Term** (`dim_exam_term[term_id]`) — 2025-S3, 2026-S4
4. **What-If Parameter** `ThresholdParam = GENERATESERIES(60, 85, 1)` (default `75`)
5. **Medical Leave Policy Toggle** — switches KPI cards between `result_status` and `result_status_with_ml`

## Best Practices Enforced
- Zero bidirectional filters (eliminates ambiguous join paths).
- All calculations stored in explicit measures inside `_Measures` table (`dax_measures.dax`).
- Corporate color palette imported via `theme_hcl_executive.json`.
