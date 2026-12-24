"""
Statistical Analysis, 240-DPI Visual Suite (8 Charts), 25-Row Hand-Check Audit
& Self-Contained Offline Interactive HTML5/SVG BI Dashboard Builder (v2.1)
Author     : Anuj Kumar Yadav (Roll No: 2500320100244)
Repository : https://github.com/A-25B/HCL_project
"""
from __future__ import annotations

import json
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd
from scipy import stats

NAVY = "#0B2A6B"
BLUE = "#2563EB"
TEAL = "#0E9F6E"
AMBER = "#D97706"
RED = "#DC2626"
PURPLE = "#7C3AED"
SLATE = "#475569"
LIGHT_BG = "#F8FAFC"
GRID = "#E2E8F0"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "grid.alpha": 0.9,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def compute_stats_and_handcheck(proc_dir: str, logs_dir: str) -> tuple[dict, pd.DataFrame]:
    os.makedirs(logs_dir, exist_ok=True)
    df_cur = pd.read_csv(os.path.join(proc_dir, "student_summary_results.csv"))
    df_all = pd.read_csv(os.path.join(proc_dir, "student_results_all_terms.csv"))
    df_marks = pd.read_csv(os.path.join(proc_dir, "merged_subject_performance.csv"))

    # 1. Pearson r + OLS + 95% CI (Fisher z)
    r_val, p_pearson = stats.pearsonr(df_cur["attendance_pct"], df_cur["overall_pct"])
    slope, intercept, _, _, std_err = stats.linregress(df_cur["attendance_pct"], df_cur["overall_pct"])
    n = len(df_cur)
    z = np.arctanh(r_val)
    se_z = 1.0 / math.sqrt(n - 3)
    ci_lo, ci_hi = float(np.tanh(z - 1.96 * se_z)), float(np.tanh(z + 1.96 * se_z))

    # 2. One-way ANOVA across CSE, ECE, IT + eta-squared
    g_cse = df_cur[df_cur["department"] == "CSE"]["overall_pct"].values
    g_ece = df_cur[df_cur["department"] == "ECE"]["overall_pct"].values
    g_it = df_cur[df_cur["department"] == "IT"]["overall_pct"].values
    f_stat, p_anova = stats.f_oneway(g_cse, g_ece, g_it)
    grand_mean = df_cur["overall_pct"].mean()
    ss_between = sum(len(g) * (g.mean() - grand_mean) ** 2 for g in (g_cse, g_ece, g_it))
    ss_total = float(((df_cur["overall_pct"] - grand_mean) ** 2).sum())
    eta_sq = float(ss_between / ss_total) if ss_total else 0.0

    # 3. Welch t-test Section A vs Section B + Cohen's d
    sec_a = df_cur[df_cur["section"] == "A"]["overall_pct"].values
    sec_b = df_cur[df_cur["section"] == "B"]["overall_pct"].values
    t_welch, p_welch = stats.ttest_ind(sec_a, sec_b, equal_var=False)
    pooled_sd = math.sqrt(((sec_a.var(ddof=1) + sec_b.var(ddof=1)) / 2.0))
    cohens_d_welch = float((sec_a.mean() - sec_b.mean()) / pooled_sd) if pooled_sd else 0.0

    # 4. Paired t-test Sem-3 -> Sem-4 + Cohen's d_z
    s3 = df_all[df_all["term_id"] == "2025-S3"].set_index("student_id")["overall_pct"]
    s4 = df_all[df_all["term_id"] == "2026-S4"].set_index("student_id")["overall_pct"]
    common = s3.index.intersection(s4.index)
    diffs = (s4.loc[common] - s3.loc[common]).values
    t_paired, p_paired = stats.ttest_rel(s4.loc[common].values, s3.loc[common].values)
    cohens_dz = float(diffs.mean() / diffs.std(ddof=1)) if diffs.std(ddof=1) else 0.0

    stats_out = {
        "pearson": {
            "r": round(float(r_val), 4),
            "r2": round(float(r_val ** 2), 4),
            "p": round(float(p_pearson), 4),
            "slope": round(float(slope), 4),
            "intercept": round(float(intercept), 4),
            "ci95": [round(ci_lo, 4), round(ci_hi, 4)],
            "plus10_pts": round(float(slope * 10), 2),
        },
        "anova": {
            "f": round(float(f_stat), 4),
            "p": round(float(p_anova), 4),
            "eta_sq": round(eta_sq, 4),
            "dept_means": {
                "CSE": round(float(g_cse.mean()), 2),
                "ECE": round(float(g_ece.mean()), 2),
                "IT": round(float(g_it.mean()), 2),
            },
        },
        "welch_t": {
            "t": round(float(t_welch), 4),
            "p": round(float(p_welch), 4),
            "cohens_d": round(cohens_d_welch, 4),
            "sec_a_mean": round(float(sec_a.mean()), 2),
            "sec_b_mean": round(float(sec_b.mean()), 2),
        },
        "paired_t": {
            "t": round(float(t_paired), 4),
            "p": round(float(p_paired), 4),
            "cohens_dz": round(cohens_dz, 4),
            "s3_mean": round(float(s3.loc[common].mean()), 2),
            "s4_mean": round(float(s4.loc[common].mean()), 2),
            "mean_diff": round(float(diffs.mean()), 2),
        },
    }
    with open(os.path.join(logs_dir, "stats_summary.json"), "w", encoding="utf-8") as f:
        json.dump(stats_out, f, indent=2)

    # 25-Student Programmatic Hand-Check Audit
    audit_cases = [
        ("STU101", "Rank #1 Tie"),
        ("STU141", "Rank #1 Tie"),
        ("STU181", "Rank #3 Tie"),
        ("STU102", "Rank #3 Tie"),
        ("STU182", "Rank #5 Tie"),
        ("STU122", "Rank #5 Tie"),
        ("STU110", "80% Boundary"),
        ("STU109", "40% Boundary"),
        ("STU106", "Token: AB"),
        ("STU115", "Token: ABSENT"),
        ("STU128", "Token: BLANK"),
        ("STU149", "Token: -1"),
        ("STU168", "Token: NA"),
        ("STU191", "Token: N/A"),
        ("STU203", "Token: A"),
        ("STU104", "Detained 85%"),
        ("STU108", "Detained 81%"),
        ("STU158", "Borderline+ML"),
        ("STU163", "Borderline+ML"),
        ("STU212", "Borderline+ML"),
        ("STU178", "Lowest Att"),
        ("STU113", "1-Subj Fail"),
        ("STU126", "Dual Fail"),
        ("STU120", "Att 124→120"),
        ("STU131", "Mark 108→100"),
    ]
    raw_marks = pd.read_csv(os.path.join(os.path.dirname(proc_dir), "raw", "raw_student_marks.csv"), dtype=str, keep_default_na=False)
    raw_marks["sid_clean"] = raw_marks["student_id"].str.strip().str.upper()
    raw_marks_s4 = raw_marks[raw_marks["term_id"] == "2026-S4"].drop_duplicates(["sid_clean", "subject_code"], keep="first")

    sub_order = ["CS401", "CS402", "CS403", "CS404", "CS405"]
    audit_rows = []
    for sid, label in audit_cases:
        row = df_cur[df_cur["student_id"] == sid].iloc[0]
        raw_sub = raw_marks_s4[raw_marks_s4["sid_clean"] == sid].set_index("subject_code")["marks_obtained"].to_dict()
        raw_str = ", ".join(raw_sub.get(sc, "") or "BLANK" for sc in sub_order)

        # Independent hand-calculation check from clean marks
        cm = df_marks[(df_marks["student_id"] == sid) & (df_marks["term_id"] == "2026-S4")]
        h_tot = float(cm["marks_obtained"].sum())
        h_pct = round(h_tot / 500.0 * 100.0, 2)
        h_abs = int((cm["is_absent"] == "Y").sum())
        h_fail = int(((cm["is_absent"] == "N") & (cm["marks_obtained"] < 40.0)).sum())
        h_att = float(row["attendance_pct"])
        if h_abs > 0 or h_fail > 0 or h_pct < 40.0 or h_att < 75.0:
            h_grd = "F"
        elif h_pct >= 90: h_grd = "A+"
        elif h_pct >= 80: h_grd = "A"
        elif h_pct >= 70: h_grd = "B+"
        elif h_pct >= 60: h_grd = "B"
        elif h_pct >= 50: h_grd = "C"
        else: h_grd = "D"

        matched = (abs(h_tot - float(row["total_marks"])) < 1e-6) and (h_grd == str(row["grade_code"]))
        rk = "—"
        if pd.notna(row["overall_rank"]):
            rk = f"#{int(row['overall_rank'])} (D#{int(row['overall_dense_rank'])})"
        audit_rows.append({
            "student_id": sid,
            "student_name": row["student_name"],
            "department": row["department"],
            "edge_case": label,
            "raw_5subj": raw_str,
            "total_marks": int(row["total_marks"]),
            "overall_pct": f"{row['overall_pct']:.2f}%",
            "att_pct": f"{row['attendance_pct']:.2f}%",
            "hand_sys_grade": f"{h_grd} / {row['grade_code']}",
            "status": str(row["result_status"]).replace("DETAINED (LOW ATTENDANCE)", "DETAINED (<75%)"),
            "rank": rk,
            "audit": "MATCH" if matched else "MISMATCH",
        })
    df_audit = pd.DataFrame(audit_rows)
    df_audit.to_csv(os.path.join(logs_dir, "handcheck_25_audit.csv"), index=False)
    assert (df_audit["audit"] == "MATCH").all(), "Hand-check mismatch!"
    return stats_out, df_audit


def build_charts(proc_dir: str, charts_dir: str, stats_out: dict) -> None:
    os.makedirs(charts_dir, exist_ok=True)
    df_cur = pd.read_csv(os.path.join(proc_dir, "student_summary_results.csv"))
    df_all = pd.read_csv(os.path.join(proc_dir, "student_results_all_terms.csv"))
    df_marks = pd.read_csv(os.path.join(proc_dir, "merged_subject_performance.csv"))
    df_sub = pd.read_csv(os.path.join(proc_dir, "dim_subject.csv"))

    # ---- FIG 3: Dept Pass Rate & Term-over-Term Growth ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.55), dpi=240, gridspec_kw={"width_ratios": [1.15, 1]})
    depts = ["CSE", "ECE", "IT"]
    raw_pass, ml_pass, avg_sc, low_cnt = [], [], [], []
    for d in depts:
        sub = df_cur[df_cur["department"] == d]
        raw_pass.append((sub["result_status"] == "PASS").mean() * 100)
        ml_pass.append((sub["result_status_with_ml"] == "PASS").mean() * 100)
        avg_sc.append(sub["overall_pct"].mean())
        low_cnt.append(int((sub["attendance_pct"] < 75.0).sum()))

    x = np.arange(len(depts))
    w = 0.25
    b1 = ax1.bar(x - w, raw_pass, w, label="Eligible Pass % (Raw)", color=NAVY)
    b2 = ax1.bar(x, ml_pass, w, label="Pass % w/ Medical Leave", color=TEAL)
    b3 = ax1.bar(x + w, avg_sc, w, label="Avg Overall Score %", color=BLUE)
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width() / 2, h + 1.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=7.0, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{d}\n(n=40, <75%={low_cnt[i]})" for i, d in enumerate(depts)])
    ax1.set_ylim(0, 103)
    ax1.set_ylabel("Percentage (%)")
    ax1.set_title("Department Pass Rate, ML Recovery & Avg Score", fontweight="bold", color="#0F172A", pad=8)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.20), ncol=3, frameon=False, fontsize=7.3)
    ax1.spines[["top", "right"]].set_visible(False)

    d_colors = {"CSE": NAVY, "ECE": TEAL, "IT": PURPLE}
    for d in depts:
        m3 = df_all[(df_all["department"] == d) & (df_all["term_id"] == "2025-S3")]["overall_pct"].mean()
        m4 = df_all[(df_all["department"] == d) & (df_all["term_id"] == "2026-S4")]["overall_pct"].mean()
        diff = m4 - m3
        ax2.plot([0, 1], [m3, m4], marker="o", linewidth=2.2, markersize=6.5, color=d_colors[d],
                 label=f"{d} ({diff:+.2f} pp)")
        ax2.text(-0.04, m3, f"{m3:.1f}%", ha="right", va="center", fontsize=7.3, color=d_colors[d], fontweight="bold")
        va_right = "center"
        if d == "IT":
            va_right = "bottom"
        elif d == "ECE":
            va_right = "top"
        ax2.text(1.04, m4, f"{m4:.1f}% ({diff:+.1f})", ha="left", va=va_right, fontsize=7.3, color=d_colors[d], fontweight="bold")
    ax2.set_xticks([0, 1])
    ax2.set_xticklabels(["Sem-3\n(2025-S3)", "Sem-4\n(2026-S4)"])
    ax2.set_xlim(-0.35, 1.55)
    vals_all = [df_all[(df_all["department"] == d) & (df_all["term_id"] == t)]["overall_pct"].mean() for d in depts for t in ("2025-S3", "2026-S4")]
    ax2.set_ylim(min(vals_all) - 2.5, max(vals_all) + 2.8)
    ax2.set_ylabel("Mean Score (%)")
    ax2.set_title(f"Term-over-Term Growth (Paired p={stats_out['paired_t']['p']:.4f})", fontweight="bold", color="#0F172A", pad=8)
    ax2.legend(loc="upper center", bbox_to_anchor=(0.5, -0.20), ncol=3, frameon=False, fontsize=7.3)
    ax2.spines[["top", "right"]].set_visible(False)

    fig.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig3_dept_and_growth.png"), dpi=240, bbox_inches="tight")
    plt.close(fig)

    # ---- FIG 4: Grade Distribution & Result Eligibility Donut ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.45), dpi=240, gridspec_kw={"width_ratios": [1.35, 1]})
    g_order = ["A+", "A", "B+", "B", "C", "D", "F"]
    g_colors = [NAVY, TEAL, "#0284C7", BLUE, PURPLE, AMBER, RED]
    g_counts = [int((df_cur["grade_code"] == g).sum()) for g in g_order]
    bars = ax1.bar(g_order, g_counts, color=g_colors, width=0.62)
    for bar, cnt in zip(bars, g_counts):
        pct = cnt / len(df_cur) * 100
        ax1.text(bar.get_x() + bar.get_width() / 2, cnt + 0.6, f"{cnt}\n({pct:.1f}%)",
                 ha="center", va="bottom", fontsize=7.2, fontweight="bold")
    ax1.set_ylim(0, max(g_counts) + 8)
    ax1.set_ylabel("Number of Students (n = 120)")
    ax1.set_title("Final Grade Distribution (Term 2026-S4)", fontweight="bold", color="#0F172A", pad=8)
    ax1.spines[["top", "right"]].set_visible(False)

    pass_c = int((df_cur["result_status"] == "PASS").sum())
    det_c = int((df_cur["result_status"] == "DETAINED (LOW ATTENDANCE)").sum())
    fail_c = int((df_cur["result_status"] == "FAIL").sum())
    abs_c = int((df_cur["result_status"] == "FAIL (ABSENT)").sum())
    sizes = [pass_c, det_c, fail_c, abs_c]
    labels = [f"PASS ({pass_c})", f"DETAINED (<75%) ({det_c})", f"FAIL (Academic) ({fail_c})", f"FAIL (Absent) ({abs_c})"]
    dcols = [TEAL, AMBER, RED, PURPLE]
    wedges, _, autotexts = ax2.pie(
        sizes, colors=dcols, startangle=90, counterclock=False,
        autopct=lambda p: f"{p:.1f}%" if p >= 4 else "",
        pctdistance=0.78, wedgeprops=dict(width=0.40, edgecolor="white", linewidth=1.8),
    )
    for at in autotexts:
        at.set_color("white")
        at.set_fontweight("bold")
        at.set_fontsize(7.3)
    ax2.text(0, 0.05, "120", ha="center", va="center", fontsize=17, fontweight="bold", color="#0F172A")
    ax2.text(0, -0.18, "Students", ha="center", va="center", fontsize=8, color=SLATE)
    ax2.set_title("Result Eligibility Breakdown", fontweight="bold", color="#0F172A", pad=8)
    ax2.legend(wedges, labels, loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=2, frameon=False, fontsize=7.2)

    fig.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig4_grades_and_eligibility.png"), dpi=240, bbox_inches="tight")
    plt.close(fig)

    # ---- FIG 5: Attendance vs Overall Marks Quadrant + OLS ----
    fig, ax = plt.subplots(figsize=(10.2, 3.65), dpi=240)
    ax.axvspan(53, 75, color="#FEF3C7", alpha=0.45, zorder=0)
    ax.axvline(75, color=RED, linestyle="--", linewidth=1.2, label="75% Attendance Rule")
    ax.axhline(40, color=SLATE, linestyle=":", linewidth=1.0, label="40% Pass Rule")

    st_styles = {
        "PASS": (TEAL, f"PASS ({pass_c})"),
        "DETAINED (LOW ATTENDANCE)": (AMBER, f"DETAINED (LOW ATTENDANCE) ({det_c})"),
        "FAIL": (RED, f"FAIL ({fail_c})"),
        "FAIL (ABSENT)": (PURPLE, f"FAIL (ABSENT) ({abs_c})"),
    }
    for st, (col, lbl) in st_styles.items():
        sub = df_cur[df_cur["result_status"] == st]
        ax.scatter(sub["attendance_pct"], sub["overall_pct"], c=col, s=28, alpha=0.88, edgecolors="white", linewidth=0.4, label=lbl, zorder=3)

    xs = np.linspace(55, 100, 100)
    ys = stats_out["pearson"]["slope"] * xs + stats_out["pearson"]["intercept"]
    ax.plot(xs, ys, color="#0F172A", linewidth=1.4,
            label=f"OLS Trend (r={stats_out['pearson']['r']:.2f}, R²={stats_out['pearson']['r2']:.2f}, p={stats_out['pearson']['p']:.3f})")

    # Annotations for notable edge-case students
    annots = [
        ("STU101", "STU101 (Rank #1 Tie, 93.6%)", (-185, -2)),
        ("STU104", "STU104 (85.2%, Detained)", (-85, 16)),
        ("STU158", "STU158 (74.2%, ML Rec)", (-130, 12)),
        ("STU126", "STU126 (31.0%, Dual Fail)", (14, -2)),
    ]
    for sid, text, offset in annots:
        r = df_cur[df_cur["student_id"] == sid].iloc[0]
        ax.annotate(
            text, (r["attendance_pct"], r["overall_pct"]),
            xytext=offset, textcoords="offset points", fontsize=7.0, fontweight="bold", color="#0F172A",
            arrowprops=dict(arrowstyle="->", color=SLATE, lw=0.7),
        )

    ax.text(56, 95, "DETAINED ZONE\n(<75% Attendance)", fontsize=7.5, fontweight="bold", color="#92400E", va="top")
    ax.set_xlim(54, 102)
    ax.set_ylim(25, 102)
    ax.set_xlabel("Attendance Percentage (%)")
    ax.set_ylabel("Overall Marks Percentage (%)")
    ax.set_title("Attendance Compliance vs. Academic Performance Quadrant (with OLS Regression)", fontweight="bold", color="#0F172A", pad=8)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=3, frameon=False, fontsize=7.2)
    ax.spines[["top", "right"]].set_visible(False)

    fig.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig5_attendance_quadrant.png"), dpi=240, bbox_inches="tight")
    plt.close(fig)

    # ---- FIG 6: Subject Breakdown & Inter-Subject Correlation Heatmap ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.25), dpi=240, gridspec_kw={"width_ratios": [1.3, 1]})
    m4 = df_marks[df_marks["term_id"] == "2026-S4"].merge(df_sub, on="subject_code")
    sub_agg = m4.groupby(["subject_code", "subject_name"], as_index=False).agg(
        avg_int=("internal_marks", "mean"),
        avg_ext=("external_marks", "mean"),
        avg_tot=("marks_obtained", "mean"),
        pass_rate=("subject_status", lambda s: (s == "PASS").mean() * 100),
    ).sort_values("subject_code", ascending=False)

    ylabels = [f"{r['subject_code']} - {r['subject_name'][:20]}" for _, r in sub_agg.iterrows()]
    ax1.barh(ylabels, sub_agg["avg_int"], color="#0284C7", height=0.58, label="Avg Internal (/30)")
    ax1.barh(ylabels, sub_agg["avg_ext"], left=sub_agg["avg_int"], color=NAVY, height=0.58, label="Avg External (/70)")
    for i, (_, r) in enumerate(sub_agg.iterrows()):
        ax1.text(r["avg_tot"] + 1.2, i, f"{r['avg_tot']:.1f}  (Pass {r['pass_rate']:.1f}%)",
                 va="center", fontsize=7.3, fontweight="bold", color="#0F172A")
    ax1.set_xlim(0, 104)
    ax1.set_xlabel("Average Marks (out of 100)")
    ax1.set_title("Subject Score Breakdown (Internal + External)", fontweight="bold", color="#0F172A", pad=8)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2, frameon=False, fontsize=7.3)
    ax1.spines[["top", "right"]].set_visible(False)

    piv = m4.pivot_table(index="student_id", columns="subject_code", values="marks_obtained", aggfunc="first")
    corr = piv.corr()
    im = ax2.imshow(corr.values, cmap="Blues", vmin=0.1, vmax=1.0)
    codes = list(corr.columns)
    ax2.set_xticks(range(len(codes)))
    ax2.set_yticks(range(len(codes)))
    ax2.set_xticklabels(codes, fontsize=7.8)
    ax2.set_yticklabels(codes, fontsize=7.8)
    for i in range(len(codes)):
        for j in range(len(codes)):
            v = corr.values[i, j]
            ax2.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7.2,
                     color="white" if v > 0.65 else "#0F172A", fontweight="bold")
    cbar = fig.colorbar(im, ax=ax2, fraction=0.046, pad=0.04)
    cbar.ax.tick_params(labelsize=7)
    ax2.set_title("Inter-Subject Marks Correlation (r)", fontweight="bold", color="#0F172A", pad=8)
    ax2.grid(False)

    fig.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig6_subject_breakdown_corr.png"), dpi=240, bbox_inches="tight")
    plt.close(fig)

    # ---- FIG 7: Pass-to-Detention Waterfall & What-If Sensitivity ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.35), dpi=240, gridspec_kw={"width_ratios": [1.05, 1.1]})
    acad_fail = fail_c + abs_c
    acad_pass = len(df_cur) - acad_fail
    ml_rec = int((df_cur["ml_recovered_flag"] == "Y").sum())
    pass_with_ml = pass_c + ml_rec

    labels_wf = ["Total\nStudents", "Academic\nFail/AB", "Academic\nPass", "Detained\n(<75%)", "Eligible\nPASS (Raw)", "ML\nRecovery", "PASS w/\nMed Leave"]
    bottoms = [0, acad_pass, 0, pass_c, 0, pass_c, 0]
    heights = [len(df_cur), acad_fail, acad_pass, det_c, pass_c, ml_rec, pass_with_ml]
    wf_cols = [NAVY, RED, "#0284C7", AMBER, TEAL, "#10B981", "#047857"]
    bar_texts = [f"{len(df_cur)}", f"-{acad_fail}", f"{acad_pass}", f"-{det_c}", f"{pass_c}", f"+{ml_rec}", f"{pass_with_ml}"]

    bars = ax1.bar(range(len(labels_wf)), heights, bottom=bottoms, color=wf_cols, width=0.62)
    for i, (b, h, txt) in enumerate(zip(bottoms, heights, bar_texts)):
        ax1.text(i, b + h + 2.2, txt, ha="center", va="bottom", fontsize=7.6, fontweight="bold", color="#0F172A")
    ax1.set_xticks(range(len(labels_wf)))
    ax1.set_xticklabels(labels_wf, fontsize=7.0)
    ax1.set_ylim(0, 140)
    ax1.set_ylabel("Student Count")
    ax1.set_title("Pass-to-Detention Waterfall & ML Recovery", fontweight="bold", color="#0F172A", pad=8)
    ax1.spines[["top", "right"]].set_visible(False)

    thresholds = np.arange(60, 86, 1)
    acad_ok = (df_cur["absent_subjects"] == 0) & (df_cur["failed_subjects"] == 0) & (df_cur["overall_pct"] >= 40.0)
    raw_rates = [((acad_ok & (df_cur["attendance_pct"] >= t)).mean() * 100) for t in thresholds]
    ml_rates = [((acad_ok & (df_cur["attendance_pct_with_ml"] >= t)).mean() * 100) for t in thresholds]
    ax2.plot(thresholds, raw_rates, marker="o", markersize=3.2, color=NAVY, linewidth=1.8, label="Raw Attendance Policy")
    ax2.plot(thresholds, ml_rates, marker="s", markersize=3.2, color=TEAL, linewidth=1.8, linestyle="--", label="With Approved Medical Leave")
    ax2.axvline(75, color=RED, linestyle=":", linewidth=1.2, label="Current 75% Mandate")
    r75 = raw_rates[15]
    m75 = ml_rates[15]
    ax2.annotate(
        f"75% Raw: {r75:.1f}%\nw/ ML: {m75:.1f}% (+{ml_rec} students)",
        (75, r75), xytext=(62.5, r75 - 8),
        fontsize=7.2, fontweight="bold", color="#0F172A",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#F1F5F9", edgecolor="#CBD5E1"),
        arrowprops=dict(arrowstyle="->", color=SLATE, lw=0.8),
    )
    ax2.set_xlabel("Attendance Threshold Policy (%)")
    ax2.set_ylabel("Eligible Pass Rate (%)")
    ax2.set_xlim(59, 86)
    ax2.set_ylim(max(45, min(raw_rates) - 4), max(ml_rates) + 6)
    ax2.set_title("What-If Policy Sensitivity Curve (60%–85%)", fontweight="bold", color="#0F172A", pad=8)
    ax2.legend(loc="lower left", frameon=False, fontsize=7.2)
    ax2.spines[["top", "right"]].set_visible(False)

    fig.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig7_waterfall_whatif.png"), dpi=240, bbox_inches="tight")
    plt.close(fig)

    # ---- FIG 8: Top 10 Merit Leaderboard ----
    fig, ax = plt.subplots(figsize=(10.2, 3.35), dpi=240)
    top10 = df_cur[df_cur["result_status"] == "PASS"].sort_values("overall_row_num").head(10).iloc[::-1]
    lbls, vals, cols = [], [], []
    rank_counts = top10["overall_rank"].value_counts().to_dict()
    for _, r in top10.iterrows():
        rk = int(r["overall_rank"])
        drk = int(r["overall_dense_rank"])
        tie_tag = " [TIE]" if rank_counts.get(rk, 0) > 1 else ""
        lbls.append(f"#{rk} (D#{drk})  {r['student_id']} {r['student_name']} ({r['department']})")
        vals.append(float(r["total_marks"]))
        cols.append(AMBER if rk == 1 else (TEAL if rk == 3 else (BLUE if rk == 5 else NAVY)))
    y_pos = np.arange(len(lbls))
    ax.barh(y_pos, vals, color=cols, height=0.62)
    for i, (_, r) in enumerate(top10.iterrows()):
        rk = int(r["overall_rank"])
        tie_tag = " [TIE]" if rank_counts.get(rk, 0) > 1 else ""
        ax.text(r["total_marks"] + 1.5, i,
                f"{int(r['total_marks'])}/500 ({r['overall_pct']:.1f}%, Att {r['attendance_pct']:.1f}%){tie_tag}",
                va="center", fontsize=7.2, fontweight="bold", color="#0F172A")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(lbls, fontsize=7.6)
    ax.set_xlim(400, 520)
    ax.set_xlabel("Total Marks (out of 500) — Zoomed Axis [400–520]")
    ax.set_title("Top 10 Merit Leaderboard (Competition RANK vs DENSE_RANK Tie Handling)", fontweight="bold", color="#0F172A", pad=8)
    ax.spines[["top", "right"]].set_visible(False)

    fig.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig8_top10_leaderboard.png"), dpi=240, bbox_inches="tight")
    plt.close(fig)

    # ---- FIG 9: Early-Warning Risk Distribution & Section Parity Boxplot ----
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.25), dpi=240, gridspec_kw={"width_ratios": [1.25, 1]})
    bins = np.arange(0, 105, 10)
    r_low = df_cur[df_cur["risk_tier"] == "LOW"]["risk_score"]
    r_med = df_cur[df_cur["risk_tier"] == "MEDIUM"]["risk_score"]
    r_hi = df_cur[df_cur["risk_tier"] == "HIGH"]["risk_score"]
    ax1.hist([r_low, r_med, r_hi], bins=bins, stacked=True, color=[TEAL, AMBER, RED],
             label=[f"LOW ({len(r_low)})", f"MEDIUM ({len(r_med)})", f"HIGH ({len(r_hi)})"], edgecolor="white", linewidth=0.6)
    ax1.set_xlabel("Composite Risk Score (0 = Safe, 100 = Critical)")
    ax1.set_ylabel("Number of Students")
    ax1.set_title("Early-Warning Student Risk Distribution", fontweight="bold", color="#0F172A", pad=8)
    ax1.legend(loc="upper right", frameon=False, fontsize=7.6)
    ax1.spines[["top", "right"]].set_visible(False)

    sec_a = df_cur[df_cur["section"] == "A"]["overall_pct"].values
    sec_b = df_cur[df_cur["section"] == "B"]["overall_pct"].values
    bp = ax2.boxplot([sec_a, sec_b], patch_artist=True, widths=0.45,
                     medianprops=dict(color="#0F172A", linewidth=1.6))
    bp["boxes"][0].set_facecolor("#BFDBFE")
    bp["boxes"][1].set_facecolor("#A7F3D0")
    ax2.set_xticks([1, 2])
    ax2.set_xticklabels([f"Section A\n(n=60, μ={sec_a.mean():.1f}%)", f"Section B\n(n=60, μ={sec_b.mean():.1f}%)"])
    ax2.set_ylabel("Overall Marks (%)")
    ax2.set_title(f"Section Parity Check (Welch t={stats_out['welch_t']['t']:.2f}, p={stats_out['welch_t']['p']:.2f})",
                  fontweight="bold", color="#0F172A", pad=8)
    ax2.spines[["top", "right"]].set_visible(False)

    fig.tight_layout()
    fig.savefig(os.path.join(charts_dir, "fig9_risk_and_parity.png"), dpi=240, bbox_inches="tight")
    plt.close(fig)

    # ---- FIG 10: Power BI Executive Overview Canvas (Simulated from Verified Metrics) ----
    fig = plt.figure(figsize=(10.2, 4.35), dpi=240, facecolor="#F1F5F9")
    # Dark header strip
    hdr = fig.add_axes([0.02, 0.87, 0.96, 0.10], facecolor="#0B193C")
    hdr.set_xticks([]); hdr.set_yticks([])
    for sp in hdr.spines.values(): sp.set_visible(False)
    hdr.text(0.015, 0.5, "POWER BI  |  STUDENT PERFORMANCE & ATTENDANCE EXECUTIVE DASHBOARD",
             color="white", fontsize=8.8, fontweight="bold", va="center")
    hdr.text(0.985, 0.5, "Slicers: Dept [All] • Section [All] • Term [2026-S4] • ML Policy [Off]",
             color="#93C5FD", fontsize=7.0, ha="right", va="center")

    pass_pct = (df_cur["result_status"] == "PASS").mean() * 100
    acad_pct = ((df_cur["absent_subjects"] == 0) & (df_cur["failed_subjects"] == 0) & (df_cur["overall_pct"] >= 40.0)).mean() * 100
    det_gap = acad_pct - pass_pct
    avg_ov = df_cur["overall_pct"].mean()
    avg_at = df_cur["attendance_pct"].mean()
    hi_cnt = int((df_cur["risk_tier"] == "HIGH").sum())
    low_at = int((df_cur["attendance_pct"] < 75.0).sum())

    kpis = [
        ("ELIGIBLE PASS RATE", f"{pass_pct:.1f}%", f"{pass_c}/120 Passed | Acad: {acad_pct:.1f}%", TEAL),
        ("DETENTION GAP", f"{det_gap:.1f} pp", f"{det_c} Detained • {ml_rec} ML Recoverable", AMBER),
        ("AVG SCORE (SEM-4)", f"{avg_ov:.1f}%", f"{stats_out['paired_t']['mean_diff']:+.2f} pp vs Sem-3 (p={stats_out['paired_t']['p']:.3f})", BLUE),
        ("HIGH-RISK STUDENTS", f"{hi_cnt}", f"Avg Att: {avg_at:.1f}% • {low_at} <75%", RED),
    ]
    for i, (ttl, big, sub, col) in enumerate(kpis):
        axk = fig.add_axes([0.02 + i * 0.244, 0.68, 0.228, 0.16], facecolor="white")
        axk.set_xticks([]); axk.set_yticks([])
        for sp in axk.spines.values(): sp.set_color("#CBD5E1"); sp.set_linewidth(0.7)
        axk.axhline(0.96, color=col, linewidth=4.0)
        axk.set_xlim(0, 1); axk.set_ylim(0, 1)
        axk.text(0.06, 0.76, ttl, fontsize=6.2, fontweight="bold", color=SLATE)
        axk.text(0.06, 0.36, big, fontsize=15.0, fontweight="bold", color="#0F172A")
        axk.text(0.06, 0.11, sub, fontsize=6.0, color=col, fontweight="bold")

    # Mini Dept chart
    ax_d = fig.add_axes([0.05, 0.39, 0.43, 0.23], facecolor="white")
    ax_d.bar(depts, raw_pass, width=0.45, color=NAVY, label="Eligible Pass %")
    ax_d.plot(depts, avg_sc, marker="o", color=TEAL, linewidth=1.8, label="Avg Score %")
    ax_d.set_ylim(45, 102)
    ax_d.set_title("Department Eligible Pass % vs Score", fontsize=7.6, fontweight="bold", pad=5)
    ax_d.tick_params(labelsize=6.8)
    ax_d.legend(fontsize=6.2, frameon=False, loc="upper center", ncol=2)
    ax_d.spines[["top", "right"]].set_visible(False)

    # Mini Scatter
    ax_s = fig.add_axes([0.55, 0.39, 0.42, 0.23], facecolor="white")
    ax_s.axvline(75, color=RED, linestyle="--", linewidth=0.9)
    for st, (col, _) in st_styles.items():
        sub = df_cur[df_cur["result_status"] == st]
        ax_s.scatter(sub["attendance_pct"], sub["overall_pct"], c=col, s=11, alpha=0.85)
    ax_s.set_title("Attendance % vs Marks % (75% Rule)", fontsize=7.6, fontweight="bold", pad=5)
    ax_s.tick_params(labelsize=6.8)
    ax_s.spines[["top", "right"]].set_visible(False)

    # Mini Subject Pass Bar
    ax_b = fig.add_axes([0.07, 0.06, 0.41, 0.22], facecolor="white")
    s_asc = sub_agg.sort_values("subject_code", ascending=False)
    ax_b.barh(s_asc["subject_code"], s_asc["pass_rate"], color="#0284C7", height=0.55)
    ax_b.set_xlim(88, 101)
    ax_b.set_title("Subject Pass Rate (%) — CS403 Bottleneck", fontsize=7.6, fontweight="bold", pad=6)
    ax_b.tick_params(labelsize=6.6)
    ax_b.spines[["top", "right"]].set_visible(False)

    # Mini Top 5 Table
    ax_t = fig.add_axes([0.52, 0.05, 0.46, 0.24], facecolor="white")
    ax_t.set_xticks([]); ax_t.set_yticks([])
    for sp in ax_t.spines.values(): sp.set_visible(False)
    ax_t.set_title("Top 5 Merit Leaderboard (Live DAX RANKX)", fontsize=7.6, fontweight="bold", pad=8)
    top5 = df_cur[df_cur["result_status"] == "PASS"].sort_values("overall_row_num").head(5)
    tdata = [[f"#{int(r['overall_rank'])}", r["student_id"], r["student_name"], r["department"], f"{int(r['total_marks'])}", f"{r['attendance_pct']:.1f}%"] for _, r in top5.iterrows()]
    tbl = ax_t.table(cellText=tdata, colLabels=["Rnk", "ID", "Student", "Dept", "Marks", "Att%"],
                     colWidths=[0.09, 0.14, 0.36, 0.11, 0.14, 0.14],
                     loc="lower center", cellLoc="center", colColours=[NAVY] * 6)
    tbl.auto_set_font_size(False); tbl.set_fontsize(6.1); tbl.scale(1, 1.08)
    for (r_i, c_i), cell in tbl.get_celld().items():
        cell.set_edgecolor("#E2E8F0")
        if r_i == 0:
            cell.get_text().set_color("white")
            cell.get_text().set_weight("bold")

    fig.savefig(os.path.join(charts_dir, "fig10_powerbi_canvas.png"), dpi=240, bbox_inches="tight")
    plt.close(fig)


def build_interactive_dashboard(proc_dir: str, out_html: str) -> None:
    os.makedirs(os.path.dirname(out_html), exist_ok=True)
    df_cur = pd.read_csv(os.path.join(proc_dir, "student_summary_results.csv"))
    records = []
    for _, r in df_cur.iterrows():
        records.append({
            "id": r["student_id"],
            "name": r["student_name"],
            "dept": r["department"],
            "sec": r["section"],
            "marks": float(r["total_marks"]),
            "pct": float(r["overall_pct"]),
            "att": float(r["attendance_pct"]),
            "att_ml": float(r["attendance_pct_with_ml"]),
            "ml": int(r["medical_leave_approved"]),
            "abs": int(r["absent_subjects"]),
            "fail": int(r["failed_subjects"]),
            "risk": float(r["risk_score"]),
            "tier": r["risk_tier"],
            "delta": None if pd.isna(r["term_delta_pp"]) else float(r["term_delta_pp"]),
            "grade": r["grade_code"],
        })
    data_json = json.dumps(records)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Student Performance & Attendance BI Dashboard — Anuj Kumar Yadav (2500320100244)</title>
<style>
  :root {{ --navy:#0B2A6B; --teal:#0E9F6E; --amber:#D97706; --red:#DC2626; --purple:#7C3AED; --bg:#F1F5F9; --card:#FFFFFF; --line:#E2E8F0; --text:#0F172A; --muted:#475569; }}
  * {{ box-sizing:border-box; margin:0; padding:0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
  body {{ background:var(--bg); color:var(--text); padding:20px; }}
  .wrap {{ max-width:1260px; margin:0 auto; }}
  header {{ background:linear-gradient(120deg,#081534,#0B2A6B); color:#fff; padding:20px 24px; border-radius:12px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:16px; }}
  header h1 {{ font-size:20px; letter-spacing:-0.2px; }}
  header p {{ font-size:12px; color:#BFDBFE; margin-top:4px; }}
  header a {{ color:#7DD3FC; text-decoration:none; }}
  .controls {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 18px; display:flex; flex-wrap:wrap; gap:18px; align-items:center; margin-bottom:16px; }}
  .ctrl {{ display:flex; align-items:center; gap:8px; font-size:13px; font-weight:600; color:var(--muted); }}
  select, button {{ padding:6px 10px; border:1px solid #CBD5E1; border-radius:6px; font-size:13px; background:#fff; color:var(--text); cursor:pointer; }}
  button.primary {{ background:var(--navy); color:#fff; border-color:var(--navy); font-weight:600; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:16px; }}
  .kpi {{ background:var(--card); border:1px solid var(--line); border-top:4px solid var(--navy); border-radius:10px; padding:14px 16px; }}
  .kpi.teal {{ border-top-color:var(--teal); }} .kpi.amber {{ border-top-color:var(--amber); }} .kpi.red {{ border-top-color:var(--red); }}
  .kpi .lbl {{ font-size:11px; text-transform:uppercase; letter-spacing:0.6px; color:var(--muted); font-weight:700; }}
  .kpi .val {{ font-size:26px; font-weight:800; margin:6px 0 2px; }}
  .kpi .sub {{ font-size:12px; color:var(--muted); }}
  .grid {{ display:grid; grid-template-columns:1.25fr 1fr; gap:14px; margin-bottom:16px; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px; }}
  .card h2 {{ font-size:14px; margin-bottom:10px; color:var(--navy); }}
  table {{ width:100%; border-collapse:collapse; font-size:12px; }}
  th {{ background:var(--navy); color:#fff; text-align:left; padding:7px 8px; position:sticky; top:0; }}
  td {{ padding:6px 8px; border-bottom:1px solid var(--line); }}
  tr:hover {{ background:#F8FAFC; cursor:pointer; }}
  .badge {{ padding:2px 7px; border-radius:999px; font-size:10px; font-weight:700; display:inline-block; }}
  .PASS {{ background:#D1FAE5; color:#065F46; }}
  .DETAINED {{ background:#FEF3C7; color:#92400E; }}
  .FAIL {{ background:#FEE2E2; color:#991B1B; }}
  .ABSENT {{ background:#EDE9FE; color:#5B21B6; }}
  .scroll {{ max-height:360px; overflow:auto; border:1px solid var(--line); border-radius:8px; }}
  .modal-bg {{ display:none; position:fixed; inset:0; background:rgba(15,23,42,0.55); align-items:center; justify-content:center; z-index:99; }}
  .modal {{ background:#fff; width:420px; max-width:92vw; border-radius:12px; padding:20px; box-shadow:0 20px 45px rgba(0,0,0,0.25); }}
  .modal h3 {{ color:var(--navy); margin-bottom:10px; }}
  .modal .row {{ display:flex; justify-content:space-between; padding:6px 0; border-bottom:1px solid var(--line); font-size:13px; }}
  @media (max-width:900px) {{ .kpis {{ grid-template-columns:repeat(2,1fr); }} .grid {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Student Performance &amp; Attendance Analytics Dashboard (v2.1)</h1>
      <p>Submitted by <strong>Anuj Kumar Yadav</strong> (Roll No: <strong>2500320100244</strong>) &bull; Term 2026-S4 &bull; Offline Interactive HTML5/SVG BI</p>
    </div>
    <div>
      <a href="https://github.com/A-25B/HCL_project" target="_blank">github.com/A-25B/HCL_project &#8599;</a>
    </div>
  </header>

  <div class="controls">
    <div class="ctrl">Dept:
      <select id="fDept"><option value="ALL">All Departments</option><option>CSE</option><option>ECE</option><option>IT</option></select>
    </div>
    <div class="ctrl">Section:
      <select id="fSec"><option value="ALL">All Sections</option><option>A</option><option>B</option></select>
    </div>
    <div class="ctrl">What-If Attendance Rule:
      <input type="range" id="fThr" min="60" max="85" value="75" step="1">
      <strong id="thrLbl" style="color:var(--navy)">75%</strong>
    </div>
    <div class="ctrl">
      <label style="cursor:pointer"><input type="checkbox" id="fML"> Apply Approved Medical Leave</label>
    </div>
    <button class="primary" onclick="exportCSV()" style="margin-left:auto">Export Filtered CSV</button>
  </div>

  <div class="kpis">
    <div class="kpi teal"><div class="lbl">Eligible Pass Rate</div><div class="val" id="kPass">--</div><div class="sub" id="kPassSub">--</div></div>
    <div class="kpi amber"><div class="lbl">Detained (&lt; Threshold)</div><div class="val" id="kDet">--</div><div class="sub" id="kDetSub">--</div></div>
    <div class="kpi"><div class="lbl">Avg Overall Score</div><div class="val" id="kAvg">--</div><div class="sub" id="kAvgSub">--</div></div>
    <div class="kpi red"><div class="lbl">High-Risk Students</div><div class="val" id="kRisk">--</div><div class="sub" id="kRiskSub">--</div></div>
  </div>

  <div class="grid">
    <div class="card">
      <h2>Attendance Compliance vs Overall Marks Quadrant (click any dot to drill down)</h2>
      <svg id="scatter" viewBox="0 0 640 310" style="width:100%;height:auto;background:#FAFCFF;border:1px solid #E2E8F0;border-radius:8px"></svg>
    </div>
    <div class="card">
      <h2>Live Student Register &amp; Status (<span id="rowCount">0</span> shown)</h2>
      <div class="scroll">
        <table>
          <thead><tr><th>ID</th><th>Name</th><th>Dept</th><th>Marks%</th><th>Att%</th><th>Status</th></tr></thead>
          <tbody id="tblBody"></tbody>
        </table>
      </div>
    </div>
  </div>
</div>

<div class="modal-bg" id="modalBg" onclick="this.style.display='none'">
  <div class="modal" onclick="event.stopPropagation()">
    <h3 id="mTitle">Student Detail</h3>
    <div id="mBody"></div>
    <div style="text-align:right;margin-top:14px"><button class="primary" onclick="document.getElementById('modalBg').style.display='none'">Close</button></div>
  </div>
</div>

<script>
const RAW = {data_json};
let CURRENT = [];

function evalStatus(r, thr, useML) {{
  const att = useML ? r.att_ml : r.att;
  if (r.abs > 0) return "FAIL (ABSENT)";
  if (r.fail > 0 || r.pct < 40) return "FAIL";
  if (att < thr) return "DETAINED";
  return "PASS";
}}

function badgeClass(s) {{
  if (s === "PASS") return "PASS";
  if (s === "DETAINED") return "DETAINED";
  if (s === "FAIL (ABSENT)") return "ABSENT";
  return "FAIL";
}}

function colorFor(s) {{
  if (s === "PASS") return "#0E9F6E";
  if (s === "DETAINED") return "#D97706";
  if (s === "FAIL (ABSENT)") return "#7C3AED";
  return "#DC2626";
}}

function openModal(r, st, att) {{
  document.getElementById("mTitle").textContent = `${{r.id}} — ${{r.name}}`;
  const items = [
    ["Department / Section", `${{r.dept}}-${{r.sec}}`],
    ["Total Marks", `${{r.marks}} / 500 (${{r.pct.toFixed(2)}}%)`],
    ["Effective Attendance", `${{att.toFixed(2)}}% (Raw ${{r.att.toFixed(2)}}% | ML +${{r.ml}} cls)`],
    ["Evaluated Status", st],
    ["Absent / Failed Subjects", `${{r.abs}} / ${{r.fail}}`],
    ["Composite Risk Score", `${{r.risk.toFixed(1)}} (${{r.tier}})`],
    ["Sem-3 → Sem-4 Delta", r.delta === null ? "—" : `${{r.delta >= 0 ? "+" : ""}}${{r.delta.toFixed(2)}} pp`],
  ];
  document.getElementById("mBody").innerHTML = items.map(([k,v]) => `<div class="row"><span style="color:#475569">${{k}}</span><strong>${{v}}</strong></div>`).join("");
  document.getElementById("modalBg").style.display = "flex";
}}

function render() {{
  const dept = document.getElementById("fDept").value;
  const sec = document.getElementById("fSec").value;
  const thr = Number(document.getElementById("fThr").value);
  const useML = document.getElementById("fML").checked;
  document.getElementById("thrLbl").textContent = thr + "%";

  CURRENT = RAW.filter(r => (dept === "ALL" || r.dept === dept) && (sec === "ALL" || r.sec === sec))
               .map(r => ({{ ...r, effAtt: useML ? r.att_ml : r.att, st: evalStatus(r, thr, useML) }}));

  const n = CURRENT.length || 1;
  const pass = CURRENT.filter(r => r.st === "PASS").length;
  const det = CURRENT.filter(r => r.st === "DETAINED").length;
  const acad = CURRENT.filter(r => r.abs === 0 && r.fail === 0 && r.pct >= 40).length;
  const avgS = CURRENT.reduce((a,b) => a + b.pct, 0) / n;
  const avgA = CURRENT.reduce((a,b) => a + b.effAtt, 0) / n;
  const hi = CURRENT.filter(r => r.tier === "HIGH").length;

  document.getElementById("kPass").textContent = (pass / n * 100).toFixed(1) + "%";
  document.getElementById("kPassSub").textContent = `${{pass}}/${{CURRENT.length}} Passed (Acad: ${{(acad/n*100).toFixed(1)}}%)`;
  document.getElementById("kDet").textContent = det;
  document.getElementById("kDetSub").textContent = `Threshold: ${{thr}}% | ML: ${{useML ? "ON" : "OFF"}}`;
  document.getElementById("kAvg").textContent = avgS.toFixed(1) + "%";
  document.getElementById("kAvgSub").textContent = `Avg Att: ${{avgA.toFixed(1)}}%`;
  document.getElementById("kRisk").textContent = hi;
  document.getElementById("kRiskSub").textContent = `Low Att (<${{thr}}%): ${{CURRENT.filter(r => r.effAtt < thr).length}}`;
  document.getElementById("rowCount").textContent = CURRENT.length;

  // Render Table
  const sorted = [...CURRENT].sort((a,b) => b.pct - a.pct);
  document.getElementById("tblBody").innerHTML = sorted.map(r => `
    <tr onclick='openModal(${{JSON.stringify(r)}}, "${{r.st}}", ${{r.effAtt}})'>
      <td><strong>${{r.id}}</strong></td><td>${{r.name}}</td><td>${{r.dept}}-${{r.sec}}</td>
      <td>${{r.pct.toFixed(1)}}%</td><td>${{r.effAtt.toFixed(1)}}%</td>
      <td><span class="badge ${{badgeClass(r.st)}}">${{r.st}}</span></td>
    </tr>`).join("");

  // Render SVG Scatter
  const svg = document.getElementById("scatter");
  const W=640, H=310, P=42;
  const sx = a => P + (Math.max(55, Math.min(100, a)) - 55) / 45 * (W - P - 18);
  const sy = m => (H - P) - (Math.max(25, Math.min(100, m)) - 25) / 75 * (H - P - 18);
  const tx = sx(thr);
  let out = `<rect x="${{P}}" y="18" width="${{Math.max(0, tx-P)}}" height="${{H-P-18}}" fill="#FEF3C7" opacity="0.45"/>`;
  [60,70,80,90,100].forEach(v => {{
    const gx = sx(v);
    out += `<line x1="${{gx}}" y1="18" x2="${{gx}}" y2="${{H-P}}" stroke="#E2E8F0"/>`;
    out += `<text x="${{gx}}" y="${{H-P+16}}" font-size="10" text-anchor="middle" fill="#475569">${{v}}%</text>`;
  }});
  [40,60,80,100].forEach(v => {{
    const gy = sy(v);
    out += `<line x1="${{P}}" y1="${{gy}}" x2="${{W-18}}" y2="${{gy}}" stroke="#E2E8F0"/>`;
    out += `<text x="${{P-6}}" y="${{gy+3}}" font-size="10" text-anchor="end" fill="#475569">${{v}}%</text>`;
  }});
  out += `<line x1="${{tx}}" y1="18" x2="${{tx}}" y2="${{H-P}}" stroke="#DC2626" stroke-dasharray="5,4" stroke-width="1.6"/>`;
  out += `<line x1="${{P}}" y1="${{sy(40)}}" x2="${{W-18}}" y2="${{sy(40)}}" stroke="#475569" stroke-dasharray="2,3" stroke-width="1.2"/>`;
  out += `<text x="${{tx+4}}" y="30" font-size="10" fill="#DC2626" font-weight="bold">${{thr}}% Rule</text>`;
  CURRENT.forEach((r, idx) => {{
    out += `<circle cx="${{sx(r.effAtt)}}" cy="${{sy(r.pct)}}" r="5" fill="${{colorFor(r.st)}}" stroke="#fff" stroke-width="1" style="cursor:pointer" data-idx="${{idx}}"><title>${{r.id}} ${{r.name}} | Marks: ${{r.pct.toFixed(1)}}% | Att: ${{r.effAtt.toFixed(1)}}% | ${{r.st}}</title></circle>`;
  }});
  svg.innerHTML = out;
  svg.querySelectorAll("circle").forEach(c => {{
    c.addEventListener("click", () => {{
      const r = CURRENT[Number(c.getAttribute("data-idx"))];
      openModal(r, r.st, r.effAtt);
    }});
  }});
}}

function exportCSV() {{
  const hdr = ["student_id","student_name","department","section","total_marks","overall_pct","effective_att_pct","status","risk_score","risk_tier"];
  const rows = CURRENT.map(r => [r.id, `"${{r.name}}"`, r.dept, r.sec, r.marks, r.pct, r.effAtt, `"${{r.st}}"`, r.risk, r.tier].join(","));
  const blob = new Blob([hdr.join(",") + "\\n" + rows.join("\\n")], {{type:"text/csv"}});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "filtered_student_results_anuj_2500320100244.csv";
  a.click();
}}

["fDept","fSec","fThr","fML"].forEach(id => document.getElementById(id).addEventListener("input", render));
render();
</script>
</body>
</html>
"""
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html)


def main():
    base = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    proc_dir = os.path.join(base, "data", "processed")
    charts_dir = os.path.join(base, "docs", "charts")
    logs_dir = os.path.join(base, "docs", "execution_logs")
    dash_path = os.path.join(base, "dashboard", "index.html")
    stats_out, _ = compute_stats_and_handcheck(proc_dir, logs_dir)
    build_charts(proc_dir, charts_dir, stats_out)
    build_interactive_dashboard(proc_dir, dash_path)
    print("Generated 8 high-DPI charts, stats_summary.json, handcheck_25_audit.csv, and dashboard/index.html")


if __name__ == "__main__":
    main()
