#!/usr/bin/env python3
"""Build a single 'Reviewer's Guide' PDF: plain-language explanations + workflow diagrams
+ key result figures for all three phases, in one document.

Reuses the workflow diagrams from the per-phase PDFs (rasterized via poppler/pdftoppm)
and the committed result figures. Run with the miniforge python:
  ~/miniforge3/bin/python3 PRISM/docs/make_reviewer_guide.py
Output: PRISM/docs/PRISM_Reviewers_Guide.pdf
"""
from __future__ import annotations
import subprocess, textwrap, shutil
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
from matplotlib.patches import FancyBboxPatch
from matplotlib.backends.backend_pdf import PdfPages

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parents[1]
NSDUH_FIG = ROOT / "NSDUH" / "corrected" / "results" / "figures"
FAERS_FIG = ROOT / "FAERS" / "pipeline" / "results" / "figures"
TMP = Path("/tmp/prism_rg"); TMP.mkdir(exist_ok=True)
NAVY = "#0b1120"; ACCENT = "#38bdf8"; INK = "#0f172a"
PDFTOPPM = shutil.which("pdftoppm") or "/opt/homebrew/bin/pdftoppm"


def rasterize(pdf, page, out_stub, r=150):
    """Render one PDF page to PNG via poppler; return the PNG path (or None)."""
    try:
        subprocess.run([PDFTOPPM, "-png", "-r", str(r), "-f", str(page), "-l", str(page),
                        str(pdf), str(TMP / out_stub)], check=True,
                       capture_output=True)
    except Exception:
        return None
    cands = sorted(TMP.glob(out_stub + "*.png"))
    return cands[0] if cands else None


def header(fig, title, subtitle=""):
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")
    ax.add_patch(FancyBboxPatch((0, 93.5), 100, 6.5, boxstyle="square,pad=0", fc=NAVY, ec="none"))
    ax.text(2.5, 96.7, title, color="white", fontsize=16, fontweight="bold", va="center")
    if subtitle:
        ax.text(97.5, 96.7, subtitle, color=ACCENT, fontsize=10, va="center", ha="right")
    return ax


def wrap_block(ax, paragraphs, x=3, y=84, width=116, fs=10.2, lh=2.5, gap=1.1):
    for para in paragraphs:
        bold = para.startswith("**")
        txt = para.strip("*")
        for line in textwrap.wrap(txt, width=width):
            ax.text(x, y, line, fontsize=fs, color=INK, va="top",
                    fontweight="bold" if bold else "normal")
            y -= lh
        y -= gap
    return y


def img_text_page(pdf, title, subtitle, img, paragraphs, img_top=0.40, img_h=0.52):
    fig = plt.figure(figsize=(11, 8.5)); fig.patch.set_facecolor("white")
    ax = header(fig, title, subtitle)
    if img and Path(img).exists():
        iax = fig.add_axes([0.03, img_top, 0.94, img_h])
        iax.imshow(mpimg.imread(str(img))); iax.axis("off")
    # text below image
    txt_ax = fig.add_axes([0, 0, 1, 1]); txt_ax.set_xlim(0, 160); txt_ax.set_ylim(0, 100)
    txt_ax.axis("off")
    wrap_block(txt_ax, paragraphs, x=4, y=int(img_top * 100) - 2, width=116)
    pdf.savefig(fig); plt.close(fig)


def cover(pdf):
    fig = plt.figure(figsize=(11, 8.5)); fig.patch.set_facecolor(NAVY)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")
    ax.text(50, 70, "PRISM", color=ACCENT, fontsize=54, fontweight="bold", ha="center")
    ax.text(50, 61, "Polysubstance Risk & Interaction Surveillance",
            color="white", fontsize=17, ha="center")
    ax.text(50, 55, "Reviewer's Guide — plain-language walkthrough of all three phases",
            color="#94a3b8", fontsize=12, ha="center")
    for i, t in enumerate([
        "Phase 1 — NSDUH national population risk model",
        "Phase 2 — FAERS real-world adverse-event signals",
        "Phase 3 — PRISM clinical engine (7-level cascade + MCP + web)"]):
        ax.text(50, 42 - i * 5, t, color="#cbd5e1", fontsize=12.5, ha="center")
    ax.text(50, 14, "Evidence-only clinical decision support · every finding auditable",
            color="#64748b", fontsize=10, ha="center", style="italic")
    pdf.savefig(fig); plt.close(fig)


P1_WF = ["**Phase 1 in one line: across the whole U.S., are people who use substances more "
         "likely to have mental illness — and is that link getting stronger over time?**",
    "NSDUH is a large annual government survey. We pooled five years (265,334 people) and "
    "used the CORRECT variables — the earlier work accidentally used a field that records "
    "whether a doctor ASKED about drug use, not actual use.",
    "We analyzed it with proper 'survey math.' This matters: the earlier work treated the "
    "data as a simple random sample, which made confidence intervals look about 50x too "
    "narrow — results that looked rock-solid but weren't. We fixed that (validated against "
    "the gold-standard R survey package).",
    "The defining decision (red diamond): in 2021 the survey changed how it asks about "
    "ADDICTION. We proved this empirically — alcohol use disorder appears to double from "
    "2020 to 2021, which is impossible in one year. So substance-USE questions use all five "
    "years; ADDICTION questions use only 2021-2024.",
    "Output: a deployable risk model (the three boxes) that tells the clinical engine the "
    "national baseline risk for any patient profile."]

P1_FIG = ["**What the heat map shows.** Each cell is an odds ratio — how much more likely "
          "mental illness is for users vs non-users (red = higher risk), by substance (rows), "
          "year (columns), and outcome (the three panels: any mental illness, serious mental "
          "illness, major depression).",
    "Finding 1 — strong, consistent risk: cannabis, methamphetamine, cocaine, hallucinogens "
    "and prescription-opioid misuse roughly double-to-triple the odds of mental illness, and "
    "stay red across every year. Alcohol is the pale row (weak once everything else is "
    "accounted for).",
    "Finding 2 — stable, not worsening: the redness does not intensify left-to-right. "
    "Formally, NONE of the 21 'did the link change over time?' tests survived correction for "
    "multiple testing. The honest headline is large-but-steady associations, not a worsening "
    "trend. Resisting the over-claim is itself a sign of rigor."]

P2_WF = ["**Phase 2 in one line: in the real world, when people are on these medications AND "
         "using substances, what actually goes wrong — and which combinations show up far more "
         "than chance?**",
    "FAERS is the FDA's adverse-event report database. We processed five years (8.7 million "
    "reports), removed duplicate updates of the same case (down to 7.5 million unique cases), "
    "found ~820,000 cases involving addiction/psychiatric medications, and detected mentions "
    "of actual substances.",
    "One honest design point (red diamond): these files contain NO doctor's-narrative text — "
    "only coded fields — so we detect substances from the structured drug/indication/reaction "
    "fields, the standard accepted method.",
    "Core analysis — 'disproportionality': for each drug -> side-effect pair we ask 'is this "
    "reported far more than expected?' using four established statistics (ROR, PRR, IC, "
    "EBGM). We found 47,103 signals, which become 'Level 6' of the clinical engine."]

P2_FIG = ["**Why this scatter plot is the credibility check.** Each dot is a drug-side-effect "
          "signal; the three axes are three different statistics (x = ROR, y = IC, color = "
          "EBGM).",
    "The dots form a tight, clean curve — meaning the four independent methods AGREE. That is "
    "exactly what you want: it shows the signals are not artifacts of one method's quirk.",
    "Validation: the very top signals were already-known textbook warnings (e.g. the "
    "olanzapine long-acting injection's sedation syndrome; valproate causing birth defects). "
    "Reproducing what we already know to be true is how we validate the method before "
    "trusting the novel findings — including the new ability to re-compute a drug's risk "
    "split by whether a substance was co-used."]

P3_WF = ["**Phase 3 in one line: when a real patient is on several medications AND using "
         "substances, can we automatically flag the dangerous combinations — including the "
         "ones standard tools miss?**",
    "There is one 'brain' (the cascade engine + database) with TWO doorways. Top doorway "
    "(MCP): an AI assistant used by a physician — it does not guess about drug safety, it "
    "CALLS this engine as a tool and reports exactly what it found. That is the safety "
    "guarantee: evidence comes from the validated engine, not the chatbot's memory. Bottom "
    "doorway: a normal website for humans.",
    "The engine is fed by Phase 1 (national risk model) and Phase 2 (real-world signals).",
    "The 7-level cascade: every drug pair is checked against seven independent evidence "
    "sources — curated databases, the live FDA label, liver-enzyme interactions, additive "
    "effects (e.g. two things that both slow breathing), dangerous drug classes, our FAERS "
    "signals, and transporter interactions. Two rules make it trustworthy: severity = the "
    "worst any level reports; confidence = how many levels agree."]

P3_FIG = ["**The headline fix.** The original system checked drug-vs-drug but NOT "
          "substance-vs-substance — so a patient on a benzodiazepine who is also using opioids "
          "(the #1 fatal overdose combination) returned ZERO warnings.",
    "We added that third check. Now the same patient (Case 14) returns LIFE-THREATENING, "
    "confirmed by five of the seven levels, automatically flags that the patient should have "
    "naloxone, and queues the right screening questionnaires.",
    "We re-ran all 14 real clinical test cases: every one correctly raised concern, and — "
    "critical for safety — NONE gave medical advice. The system surfaces evidence; the "
    "clinician decides. Every conclusion is logged with the exact sources that produced it."]

NEXT = ["**Where this leaves you — choosing next steps.** The three questions a reviewer would "
        "probe next, each of which can be built:",
    "1. 'Is the science current and citable?' -> a literature deep-dive backing every claim "
    "with 2023-2025 sources and a reference list (strengthens Significance and Approach).",
    "2. 'How would this actually be used and evaluated?' -> the dual-use patient interface "
    "(plain-language risk cards, harm-reduction resources) plus a written evaluation plan "
    "(silent-mode pilot, clinician-concordance study) — Broader Impacts and Approach.",
    "3. 'Is the methodology best-in-class?' -> analytic upgrades: dose-graded severity "
    "instead of categories; a full Bayesian FAERS model; calibrating the confidence scale.",
    "Full detail lives in PRISM/docs/ (00 architecture, 01-03 phases, 04 cascade levels with "
    "literature, 05 dual-use platform) and the three phase workflow PDFs."]


def main():
    p1 = rasterize(DOCS / "Phase1_NSDUH_Workflow.pdf", 1, "p1wf")
    p2 = rasterize(DOCS / "Phase2_FAERS_Workflow.pdf", 1, "p2wf")
    p3a = rasterize(DOCS / "Phase3_MCP_Cascade_Workflow.pdf", 1, "p3arch")
    p3b = rasterize(DOCS / "Phase3_MCP_Cascade_Workflow.pdf", 2, "p3case")

    out = DOCS / "PRISM_Reviewers_Guide.pdf"
    with PdfPages(out) as pdf:
        cover(pdf)
        img_text_page(pdf, "Phase 1 — National Population Study (NSDUH)", "workflow", p1, P1_WF)
        img_text_page(pdf, "Phase 1 — Result: the risk heat map", "finding",
                       NSDUH_FIG / "fig3_heatmap.png", P1_FIG, img_top=0.55, img_h=0.34)
        img_text_page(pdf, "Phase 2 — Real-World Side-Effect Reports (FAERS)", "workflow", p2, P2_WF)
        img_text_page(pdf, "Phase 2 — Result: do the methods agree?", "finding",
                       FAERS_FIG / "fig4_method_comparison.png", P2_FIG, img_top=0.45, img_h=0.46)
        img_text_page(pdf, "Phase 3 — The Clinical Engine (architecture)", "how it works", p3a, P3_WF)
        img_text_page(pdf, "Phase 3 — The safety fix (Case 14)", "validation", p3b, P3_FIG)
        # closing text page
        fig = plt.figure(figsize=(11, 8.5)); fig.patch.set_facecolor("white")
        ax = header(fig, "Next Steps — for the reviewer to decide", "")
        tax = fig.add_axes([0, 0, 1, 1]); tax.set_xlim(0, 160); tax.set_ylim(0, 100); tax.axis("off")
        wrap_block(tax, NEXT, x=4, y=86, width=116)
        pdf.savefig(fig); plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
