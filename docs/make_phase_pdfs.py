#!/usr/bin/env python3
"""Generate 3 phase-workflow PDFs (Phase 1 NSDUH, Phase 2 FAERS, Phase 3 MCP cascade).

Each PDF walks the phase's analysis as a flowchart (steps, decision diamonds, data flow,
inputs/outputs), then a methods page, then embedded result figures with captions.
Pure matplotlib (multi-page via PdfPages). Run with the miniforge python.

  ~/miniforge3/bin/python3 PRISM/docs/make_phase_pdfs.py
Outputs: PRISM/docs/Phase1_NSDUH_Workflow.pdf, Phase2_FAERS_Workflow.pdf,
         Phase3_MCP_Cascade_Workflow.pdf
"""
from __future__ import annotations
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.image as mpimg

ROOT = Path(__file__).resolve().parents[2]            # Projects_CSK
NSDUH_FIG = ROOT / "NSDUH" / "corrected" / "results" / "figures"
FAERS_FIG = ROOT / "FAERS" / "pipeline" / "results" / "figures"
OUT = Path(__file__).resolve().parent

NAVY = "#0b1120"; PANEL = "#16233f"; ACCENT = "#38bdf8"
OKC = "#34d399"; WARN = "#fbbf24"; DANGER = "#f43f5e"; INK = "#0b1120"
KIND = {"step": "#1d3a5f", "data": "#14532d", "decision": "#7c2d12",
        "output": "#3730a3", "external": "#334155"}


def _fig(title, subtitle=""):
    fig = plt.figure(figsize=(11, 8.5)); fig.patch.set_facecolor("white")
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, 94), 100, 6, boxstyle="square,pad=0",
                 fc=NAVY, ec="none"))
    ax.text(3, 97, title, color="white", fontsize=17, fontweight="bold", va="center")
    if subtitle:
        ax.text(97, 97, subtitle, color=ACCENT, fontsize=10, va="center", ha="right")
    return fig, ax


def box(ax, x, y, w, h, text, kind="step", fs=9, text_color="white"):
    style = "round,pad=0.3,rounding_size=1.2" if kind != "decision" else "round,pad=0.2"
    if kind == "decision":
        pts = [[x, y + h / 2], [x + w / 2, y + h], [x + w, y + h / 2], [x + w / 2, y]]
        ax.add_patch(Polygon(pts, closed=True, fc=KIND[kind], ec="white", lw=1.2))
    else:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style,
                     fc=KIND[kind], ec="white", lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, color=text_color, fontsize=fs,
            ha="center", va="center", wrap=True, fontweight="medium")
    return (x + w / 2, y, x + w / 2, y + h, x, y + h / 2, x + w, y + h / 2)  # anchors


def arrow(ax, xy1, xy2, label="", color="#1e293b", style="-|>"):
    ax.add_patch(FancyArrowPatch(xy1, xy2, arrowstyle=style, mutation_scale=14,
                 color=color, lw=1.6, shrinkA=2, shrinkB=2))
    if label:
        mx, my = (xy1[0] + xy2[0]) / 2, (xy1[1] + xy2[1]) / 2
        ax.text(mx + 1.5, my, label, fontsize=7.5, color="#334155", style="italic")


def legend(ax, y=2.5):
    items = [("Process step", KIND["step"]), ("Data artifact", KIND["data"]),
             ("Decision", KIND["decision"]), ("Output/export", KIND["output"]),
             ("External source", KIND["external"])]
    x = 3
    for lab, c in items:
        ax.add_patch(FancyBboxPatch((x, y), 3, 2.2, boxstyle="round,pad=0.1", fc=c, ec="white"))
        ax.text(x + 3.6, y + 1.1, lab, fontsize=8, color="#334155", va="center"); x += 19


def text_page(pdf, title, subtitle, lines):
    fig, ax = _fig(title, subtitle)
    y = 88
    for kind, txt in lines:
        if kind == "h":
            ax.text(4, y, txt, fontsize=12, fontweight="bold", color=ACCENT); y -= 4
        elif kind == "b":
            ax.text(6, y, "•  " + txt, fontsize=9.5, color="#0f172a", va="top", wrap=True); y -= 3.4
        else:
            ax.text(4, y, txt, fontsize=9.5, color="#0f172a", va="top"); y -= 3.4
    pdf.savefig(fig); plt.close(fig)


def figure_page(pdf, title, subtitle, img_caps):
    imgs = [(p, c) for p, c in img_caps if Path(p).exists()]
    if not imgs:
        return
    fig, ax = _fig(title, subtitle)
    n = len(imgs); rows = (n + 1) // 2
    for i, (p, cap) in enumerate(imgs):
        sub = fig.add_subplot(rows, 2, i + 1)
        sub.imshow(mpimg.imread(p)); sub.axis("off")
        sub.set_title(cap, fontsize=8, color="#0f172a")
    fig.subplots_adjust(top=0.9, bottom=0.03, hspace=0.25)
    pdf.savefig(fig); plt.close(fig)


# ───────────────────────── PHASE 1 ─────────────────────────
def phase1():
    with PdfPages(OUT / "Phase1_NSDUH_Workflow.pdf") as pdf:
        fig, ax = _fig("Phase 1 — NSDUH Population Risk Model", "Workflow")
        ax.text(4, 90, "Aim: survey-correct association of substance use with mental illness "
                "(AMI/SMI/MDE), 2020–2024, and a deployable risk model for PRISM.",
                fontsize=10, color="#0f172a")
        a = box(ax, 6, 78, 26, 7, "Raw NSDUH tab files\n2020 + 2021–2024", "external", 8.5)
        b = box(ax, 40, 78, 26, 7, "01 Extract + crosswalk\n(correct USE vars, not HPUSE*)", "step", 8)
        c = box(ax, 74, 78, 22, 7, "Analytic dataset\nn=265,334", "data", 8.5)
        arrow(ax, (a[6], a[7]), (b[4], b[5])); arrow(ax, (b[6], b[7]), (c[4], c[5]))
        d = box(ax, 36, 64, 30, 8, "DSM-IV→DSM-5\nmeasurement break?", "decision", 8)
        arrow(ax, (c[0], c[1]), (d[2], d[3]), "verify")
        e = box(ax, 6, 64, 24, 7, "USE + AMI/SMI/MDE:\npool 5 yrs", "step", 8)
        f = box(ax, 72, 64, 24, 7, "SUD outcomes:\n2021–24 only", "step", 8)
        arrow(ax, (d[4], d[5]), (e[6], e[7]), "use vars")
        arrow(ax, (d[6], d[7]), (f[4], f[5]), "SUD")
        g = box(ax, 6, 50, 40, 8, "survey_design.py — design-based GLM\n(Taylor linearization; df=100)", "step", 8)
        arrow(ax, (e[0], e[1]), (g[0], g[3]))
        h = box(ax, 54, 50, 42, 8, "02 Primary models · 03 Interaction\n· 04 Subgroups · 05 Sensitivity (BH-FDR)", "step", 8)
        arrow(ax, (g[6], g[7]), (h[4], h[5]))
        i = box(ax, 20, 36, 60, 7, "06 Risk stratification — predicted probability per profile", "step", 8.5)
        arrow(ax, (h[0], h[1]), (i[0], i[3]))
        j = box(ax, 8, 23, 26, 7, "model_coefficients.json", "output", 8)
        k = box(ax, 37, 23, 26, 7, "risk_profiles.csv", "output", 8)
        l = box(ax, 66, 23, 26, 7, "annual_trends.csv", "output", 8)
        for t in (j, k, l): arrow(ax, (i[0], i[1]), (t[0], t[3]))
        ax.text(50, 17, "→ imported into prism_db (Phase 3): population prior for the cascade",
                fontsize=9, color=ACCENT, ha="center", fontweight="bold")
        legend(ax); pdf.savefig(fig); plt.close(fig)

        text_page(pdf, "Phase 1 — Methods & Key Findings", "Analysis", [
            ("h", "Corrected methodology (4 fixes)"),
            ("b", "True past-year USE recodes (MRJYR/ALCYR/…), not provider-asked HPUSE*"),
            ("b", "Probability weights + design-based variance (not freq_weights)"),
            ("b", "Stratified multistage Taylor linearization (VESTR stratum, VEREP PSU)"),
            ("b", "Pooled weight = single-year weight / 5"),
            ("h", "Validation"),
            ("b", "Design SE 0.022 ≈ R-survey cluster-robust; naive freq_weights gave 0.0004"),
            ("h", "Headline (FDR-controlled)"),
            ("b", "Strong adjusted ORs: cannabis/meth/Rx-opioid/hallucinogens 1.5–2.3"),
            ("b", "Associations STABLE: 0/21 YEAR×substance interactions survive BH-FDR"),
            ("b", "Cannabis→AMI stronger in females (OR 2.33 vs 1.87, p<0.0001)"),
            ("b", "Highest risk: young women in poverty, meth+Rx-opioid (~74% pred. AMI)"),
            ("h", "Measurement caveat (rigor)"),
            ("b", "2021 redesign: alcohol-UD 'doubles' 5.4→10.6% — instrument artifact, handled by era split"),
        ])
        figure_page(pdf, "Phase 1 — Result Figures", "Outputs", [
            (NSDUH_FIG / "fig1_forest_AMI.png", "Year-specific adjusted ORs (forest)"),
            (NSDUH_FIG / "fig3_heatmap.png", "OR heat map: substance × year × outcome"),
            (NSDUH_FIG / "fig2_interaction_MRJYR_AMI.png", "Cannabis × AMI interaction"),
        ])
    print("wrote Phase1_NSDUH_Workflow.pdf")


# ───────────────────────── PHASE 2 ─────────────────────────
def phase2():
    with PdfPages(OUT / "Phase2_FAERS_Workflow.pdf") as pdf:
        fig, ax = _fig("Phase 2 — FAERS Pharmacovigilance", "Workflow")
        ax.text(4, 90, "Aim: disproportionality signals linking SUD medications, substances, "
                "and adverse events (2020Q1–2024Q4).", fontsize=10, color="#0f172a")
        s = [
            box(ax, 30, 80, 40, 6, "20 FAERS quarterly ASCII files", "external", 9),
            box(ax, 30, 71, 40, 6, "01 Parse 6 tables · 8.74M report-versions", "step", 8.5),
            box(ax, 30, 62, 40, 6, "De-duplicate → 7.47M unique cases (14.4% dups)", "step", 8.5),
            box(ax, 30, 53, 40, 6, "03 SUD-med filter (33 generics) → 819,964 cases", "step", 8.5),
            box(ax, 30, 44, 40, 6, "Substance detection (regex) → 58,646 cases", "step", 8.5),
            box(ax, 30, 35, 40, 6, "Build (drug, substance, AE) triples; 100,650 DECs", "step", 8.5),
        ]
        for i in range(len(s) - 1):
            arrow(ax, (s[i][0], s[i][1]), (s[i + 1][0], s[i + 1][3]))
        d = box(ax, 6, 35, 18, 6, "narratives?", "decision", 8)
        ax.text(15, 31, "none in ASCII →\nuse structured fields", fontsize=7, color=DANGER, ha="center", va="top")
        arrow(ax, (d[6], d[7]), (s[4][4], s[4][5]))
        da = box(ax, 18, 24, 64, 7, "10 Disproportionality — ROR · PRR · IC(BCPNN) · EBGM(EB05)\n47,103 signals; substance-stratified ROR (novel)", "step", 8.5)
        arrow(ax, (s[5][0], s[5][1]), (da[0], da[3]))
        v = box(ax, 8, 13, 36, 7, "12 Validation: top signals =\nknown FDA black-box AEs", "step", 8)
        o = box(ax, 56, 13, 36, 7, "faers_drug_substance_signals.csv", "output", 8.5)
        arrow(ax, (da[4], da[5]), (v[6], v[7])); arrow(ax, (da[6], da[7]), (o[4], o[5]))
        ax.text(50, 7, "→ imported into faers_signals (Phase 3): cascade Level 6",
                fontsize=9, color=ACCENT, ha="center", fontweight="bold")
        legend(ax); pdf.savefig(fig); plt.close(fig)

        text_page(pdf, "Phase 2 — Methods & Validation", "Analysis", [
            ("h", "Disproportionality (4 methods)"),
            ("b", "ROR + 95% CI; PRR + χ²; IC (BCPNN shrinkage, IC025); EBGM (EB gamma, EB05)"),
            ("b", "Signal rule: ROR>2 ∧ ROR_lo>1 ∧ n≥3; evidence grade A–D; cross-method agreement"),
            ("b", "Novel: substance-stratified ROR (with vs without co-mention) + z-test"),
            ("h", "Data-reality finding"),
            ("b", "FAERS ASCII has NO narratives → detection over drugname/prod_ai/indi_pt/PT"),
            ("h", "Validation (positive controls reproduced)"),
            ("b", "olanzapine→post-injection delirium/sedation (Zyprexa Relprevv)"),
            ("b", "valproate→foetal anticonvulsant syndrome / congenital malformations"),
            ("b", "acamprosate→Wernicke-Korsakoff; disulfiram→alcohol intolerance"),
            ("b", "Detector passes all exclusion-homonym + positive-control tests"),
        ])
        figure_page(pdf, "Phase 2 — Result Figures", "Outputs", [
            (FAERS_FIG / "fig1_flow.png", "Processing flow"),
            (FAERS_FIG / "fig2_substance_modification_heatmap.png", "Substance-modified ROR"),
            (FAERS_FIG / "fig3_temporal.png", "Temporal ROR trends"),
            (FAERS_FIG / "fig4_method_comparison.png", "Method concordance"),
        ])
    print("wrote Phase2_FAERS_Workflow.pdf")


# ───────────────────────── PHASE 3 ─────────────────────────
def phase3():
    with PdfPages(OUT / "Phase3_MCP_Cascade_Workflow.pdf") as pdf:
        # architecture page
        fig, ax = _fig("Phase 3 — MCP Integration & 7-Level Cascade", "Architecture")
        phys = box(ax, 6, 80, 28, 8, "Physician / LLM agent\n(Claude Desktop, Code)", "external", 8)
        pat = box(ax, 6, 64, 28, 8, "Patient / Physician\n(web browser)", "external", 8)
        mcp = box(ax, 40, 80, 26, 8, "MCP SERVER\nserver.py · 47 tools", "step", 8.5)
        api = box(ax, 40, 64, 26, 8, "FastAPI bridge\napi/app.py", "step", 8.5)
        casc = box(ax, 72, 72, 24, 9, "CASCADE ENGINE\ncascade.py", "output", 8.5)
        db = box(ax, 72, 56, 24, 8, "PostgreSQL\nprism_db (29 tbl)", "data", 8.5)
        arrow(ax, (phys[6], phys[7]), (mcp[4], mcp[5]), "MCP")
        arrow(ax, (pat[6], pat[7]), (api[4], api[5]), "HTTP")
        arrow(ax, (mcp[6], mcp[7]), (casc[4], casc[5]))
        arrow(ax, (api[6], api[7]), (casc[4], casc[5] - 6))
        arrow(ax, (casc[0], casc[1]), (db[0], db[3]))
        ax.text(50, 50, "Phase 1 coefficients/profiles + Phase 2 FAERS signals → prism_db → cascade",
                fontsize=9, color=ACCENT, ha="center", fontweight="bold")
        # the 7 levels stacked
        levels = ["L1  DDInter/DrugBank + substance KB (Case-14 fix)",
                  "L2  FDA label (OpenFDA) — live",
                  "L3  CYP450 enzyme interactions",
                  "L4  Pharmacodynamic stacks (CNS/serotonergic/QTc…)",
                  "L5  Pharmacological class combos (opioid+benzo black box)",
                  "L6  FAERS disproportionality (Phase 2)",
                  "L7  DrugBank DDI + transporters"]
        y = 42
        for lv in levels:
            box(ax, 14, y, 72, 4.4, lv, "step", 8.2); y -= 5.2
        ax.text(50, 3.5, "severity = worst level · confidence = #levels corroborating",
                fontsize=9, color="#0f172a", ha="center", style="italic")
        pdf.savefig(fig); plt.close(fig)

        # comprehensive-check workflow page
        fig, ax = _fig("Phase 3 — Comprehensive Check Workflow", "Case 14 trace")
        a = box(ax, 8, 82, 84, 6, "run_comprehensive_interaction_check(patient_id)", "step", 9)
        c1 = box(ax, 6, 70, 27, 7, "check_drug_drug\n(7-level)", "step", 8)
        c2 = box(ax, 37, 70, 27, 7, "check_substance_drug\n(proxy + 7-level)", "step", 8)
        c3 = box(ax, 68, 70, 27, 7, "check_substance_substance\n(NEW — Case-14 fix)", "step", 8)
        for cc in (c1, c2, c3): arrow(ax, (a[0], a[1]), (cc[0], cc[3]))
        syn = box(ax, 14, 58, 72, 6, "Compound-risk synthesis (triple CNS stack, naloxone, cocaethylene, Beers…)", "step", 8)
        for cc in (c1, c2, c3): arrow(ax, (cc[0], cc[1]), (syn[0], syn[3]))
        scr = box(ax, 14, 48, 72, 6, "Auto-screening queue (AUDIT/DAST/GAD-7/PHQ-9/Beers)", "step", 8)
        arrow(ax, (syn[0], syn[1]), (scr[0], scr[3]))
        au = box(ax, 14, 38, 72, 6, "Audit trail → cascade_results · compound_risk_alerts · screening_queue", "data", 8)
        arrow(ax, (scr[0], scr[1]), (au[0], au[3]))
        ax.text(50, 31, "CASE 14: benzodiazepines + opioids", fontsize=11, color=DANGER,
                ha="center", fontweight="bold")
        res = box(ax, 18, 20, 64, 8, "→ LIFE_THREATENING  (levels 1,4,5,6,7 · black box)\nwas ZERO before the cascade upgrade", "decision", 9)
        arrow(ax, (au[0], au[1]), (res[0], res[3]))
        ax.text(50, 12, "14/14 scenarios: all detect concern · 0 overstep into advice",
                fontsize=9.5, color=OKC, ha="center", fontweight="bold")
        legend(ax); pdf.savefig(fig); plt.close(fig)

        text_page(pdf, "Phase 3 — Delivered & NSF Upgrade Path", "Summary", [
            ("h", "Delivered"),
            ("b", "5 new tables; 7-level cascade; 47 MCP tools (spec asked 42)"),
            ("b", "Phase 1/2 data imported (47,103 FAERS signals, 1,188 risk profiles)"),
            ("b", "Live OpenFDA L2 + RxNorm; FastAPI bridge; Next.js 8-page web app (builds clean)"),
            ("b", "Case-14 fix verified end-to-end; 14-scenario validation passes"),
            ("h", "NSF-grade upgrades"),
            ("b", "Quantitative severity: Level-4 weighted burden scores; Level-3 AUC-ratio"),
            ("b", "Full MGPS empirical Bayes for FAERS; calibrate confidence mapping"),
            ("b", "Prospective silent-mode evaluation + clinician concordance study"),
            ("b", "Dual-use patient surface (plain-language, harm reduction)"),
            ("b", "Provenance/version stamping for SaMD-style auditability"),
        ])
    print("wrote Phase3_MCP_Cascade_Workflow.pdf")


if __name__ == "__main__":
    phase1(); phase2(); phase3()
    print("All 3 phase workflow PDFs written to", OUT)
