"""Run evaluate_regimen for each of case 13's three candidate regimens
and print a side-by-side comparison.

Usage:
    python -m src.db.case13_regimens
"""

from __future__ import annotations

from src.db.validate import evaluate_regimen

CASE_13 = 13

REGIMENS = {
    "A: lisdex + mirtazapine":
        ["lisdexamphetamine", "mirtazapine"],
    "B: lisdex + mirtazapine + risperidone":
        ["lisdexamphetamine", "mirtazapine", "risperidone"],
    "C: lisdex + mirtazapine + aripiprazole":
        ["lisdexamphetamine", "mirtazapine", "aripiprazole"],
}

SEV_ICON = {"major": "[MAJOR]", "moderate": "[MOD]", "minor": "[MIN]"}


def render(name: str, result: dict) -> str:
    out = [f"\n{'=' * 78}", f"REGIMEN {name}", "=" * 78]
    out.append(f"Overall risk: {result['overall'].upper()}")

    def section(title: str, rows: list, fmt):
        out.append(f"\n--- {title} ({len(rows)}) ---")
        if not rows:
            out.append("  (none)")
            return
        for r in rows:
            out.append("  " + fmt(r))

    section("Drug-substance flags", result["drug_substance"],
            lambda r: f"{SEV_ICON.get(r['severity'], '')} {r['drug']} <-> "
                       f"{r['substance_name']}: {r['clinical_effect']}")
    section("Drug-drug vs existing meds", result["drug_drug_with_existing"],
            lambda r: f"{SEV_ICON.get(r['severity'], '')} {r['a']} <-> {r['b']}: "
                       f"{r['clinical_effect']}")
    section("Drug-drug within candidate regimen", result["drug_drug_within_candidates"],
            lambda r: f"{SEV_ICON.get(r['severity'], '')} {r['a']} <-> {r['b']}: "
                       f"{r['clinical_effect']}")
    section("Pregnancy / teratogen", result["pregnancy"],
            lambda r: f"{SEV_ICON.get(r['severity'], '')} {r['drug']}: {r['description'][:120]}")
    section("BEERS elderly", result["beers"],
            lambda r: f"{SEV_ICON.get(r['severity'], '')} {r['drug']}: {r['description'][:120]}")
    section("Initiation cautions", result["initiation_cautions"],
            lambda r: f"{SEV_ICON.get(r['severity'], '')} {r['drug']}: {r['description'][:160]}")
    section("Baseline labs missing", result["baseline_labs_missing"],
            lambda r: f"{SEV_ICON.get(r['severity'], '')} {r['drug']} needs "
                       f"{r['labs_missing']}: {r['description'][:120]}")
    return "\n".join(out)


def main():
    print("CASE 13 — late 20s M; substance-induced psychotic disorder, "
          "amphetamine dependence,\n          hallucinogen abuse, nicotine abuse. No current meds.")
    print("Clinician question: \"safety profile for initial treatment.\"")
    print("Clinician was considering three regimens; PRISM evaluates each.\n")
    results = {name: evaluate_regimen(CASE_13, drugs) for name, drugs in REGIMENS.items()}
    for name, res in results.items():
        print(render(name, res))

    # Summary line
    print("\n" + "=" * 78)
    print("OVERALL VERDICT")
    print("=" * 78)
    for name, res in results.items():
        cautions = len(res["initiation_cautions"])
        ds = len(res["drug_substance"])
        dd = len(res["drug_drug_with_existing"]) + len(res["drug_drug_within_candidates"])
        print(f"  {name:<50}  overall={res['overall']:<10} "
              f"cautions={cautions} D-S={ds} D-D={dd}")


if __name__ == "__main__":
    main()
