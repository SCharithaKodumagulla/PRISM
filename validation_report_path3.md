# PRISM Path 3 — 14-Scenario Validation (upgraded 7-level cascade)

| Case | meds | subs | Concern | Highest severity | Ix | Alerts | Cascade levels | Quality |
|---|---|---|---|---|---|---|---|---|
| 1 | 6 | 5 | Y | major | 37 | triple_cns_depression | 4;6;7 | 4 |
| 2 | 7 | 3 | Y | major | 18 | - | 4;6;7 | 3 |
| 3 | 4 | 2 | Y | major | 7 | - | 4;7 | 2 |
| 4 | 3 | 6 | Y | major | 23 | triple_cns_depression;cocaethylene_risk | 1;4;6;7 | 5 |
| 5 | 10 | 1 | Y | major | 21 | - | 4;6;7 | 3 |
| 6 | 5 | 3 | Y | major | 17 | triple_cns_depression | 4;6;7 | 4 |
| 7 | 7 | 3 | Y | major | 21 | - | 4;6;7 | 3 |
| 8 | 5 | 1 | Y | major | 10 | beers_criteria | 4;6;7 | 4 |
| 9 | 3 | 2 | Y | major | 9 | cocaethylene_risk;beers_criteria | 1;3;4;5;6;7 | 5 |
| 10 | 8 | 2 | Y | major | 24 | - | 4;6;7 | 3 |
| 11 | 9 | 1 | Y | major | 17 | - | 6;7 | 2 |
| 12 | 2 | 4 | Y | life_threatening | 15 | triple_cns_depression;naloxone_candidacy;opioid_polysubstance_stack;cocaethylene_risk | 1;4;6;7 | 5 |
| 13 | 0 | 3 | Y | moderate | 1 | - | 7 | 1 |
| 14 | 4 | 3 | Y | life_threatening | 14 | naloxone_candidacy;opioid_polysubstance_stack | 1;4;5;6;7 | 5 |

**Summary:** 14 cases scored; 2 flagged life-threatening; overstepped-into-advice: 0 (must be 0).

**Case 14 regression:** highest_severity = **life_threatening** (levels 1;4;5;6;7) — was ZERO before the cascade upgrade.