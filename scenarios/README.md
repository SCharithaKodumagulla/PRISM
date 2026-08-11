# Validation scenarios

PRISM is validated against 14 clinical scenarios. There are two case sets.

| Set | File | Distributed? | Purpose |
|---|---|---|---|
| **Synthetic** | `scenarios/scenarios_synthetic.json` | Yes — in this repo | Lets anyone run the full 14-scenario harness and CI without clinical source material |
| **Private** | `private/scenarios_real.json`, `private/Scenarios.docx` | **No** — gitignored | The de-identified case series behind the published `validation_report_path3.md` |

The private set is real clinical material and is deliberately excluded from version
control. It was purged from git history, not merely deleted from the working tree.

## Why the synthetic set is a valid substitute

The cascade reads only four things per case: the medication list, the substance list, the
`age_group` band, and keyword matches over the diagnosis text (`pregnan`, `anxiet`,
`depress`, `dementia|tbi|cognitive`). The synthetic cases preserve all four, so they
exercise the same code paths.

Measured equivalence — running both sets through `validate_scenarios.py`:

- **`highest_severity` is identical for all 14 cases**, including both `life_threatening`
  cases (12 and 14).
- The Case 14 regression holds: benzodiazepine + opioid → `life_threatening`.
- `overstepped_into_advice` is 0 in both.
- Case 13 scores quality 1 in both (it has no medications by design, so only the
  substance–substance path can fire).

Interaction *counts* differ slightly because the synthetic set corrects data-quality
artifacts from the original docx ingestion:

| Case | Difference | Cause |
|---|---|---|
| 1 | 29 vs 37 interactions | duplicate `alcohol` substance row removed |
| 3 | 4 vs 7 | duplicate `haloperidol` medication row removed |
| 6 | no `triple_cns_depression` alert | `phenibut` was listed as *both* a medication and a substance; it is a novel substance, not a prescription drug, so the duplicate medication entry was dropped |
| 7, 14 | fewer meds | truncated ingestion artifacts `birth` (from "birth control") and `benzoyl` removed |
| 11 | 8 vs 9 meds | duplicate `insulin` / `insulin glargine` collapsed |

Level 2 (OpenFDA) fires in the synthetic run and not in the published one purely because
the published run executed without network access — it is an environment difference, not a
data difference.

## Reproducing

Public clone (synthetic):

```bash
createdb prism_db
psql prism_db -f src/db/schema.sql
psql prism_db -f src/db/migrations_path3.sql
python -m src.db.seed --reference-only      # curated KB, no patient data
python -m src.db.load_scenarios --replace   # 14 synthetic cases
python src/db/import_path3_data.py          # NSDUH + FAERS exports
python validate_scenarios.py                # writes validation_report_path3.md
```

Reproducing the published table (requires the private set):

```bash
python -m src.db.load_scenarios --file private/scenarios_real.json --replace
python validate_scenarios.py
```

`validation_report_synthetic.md` in the repo root is the committed output of the synthetic
run; `validation_report_path3.md` is the published result from the private set.
