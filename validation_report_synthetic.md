# PRISM Path 3 — 14-Scenario Validation (upgraded 7-level cascade)

| Case | meds | subs | Concern | Highest severity | Ix | Alerts | Cascade levels | Quality |
|---|---|---|---|---|---|---|---|---|
| 1 | 6 | 4 | Y | major | 29 | triple_cns_depression | 2;4;6;7 | 5 |
| 2 | 7 | 3 | Y | major | 18 | - | 4;6;7 | 3 |
| 3 | 3 | 2 | Y | major | 4 | - | 2;7 | 2 |
| 4 | 3 | 6 | Y | major | 23 | triple_cns_depression;cocaethylene_risk | 1;4;6;7 | 5 |
| 5 | 10 | 1 | Y | major | 22 | - | 2;4;6;7 | 4 |
| 6 | 4 | 3 | Y | major | 13 | - | 2;4;6;7 | 4 |
| 7 | 7 | 3 | Y | major | 19 | - | 2;4;6;7 | 4 |
| 8 | 5 | 1 | Y | major | 10 | beers_criteria | 4;6;7 | 4 |
| 9 | 3 | 2 | Y | major | 9 | cocaethylene_risk;beers_criteria | 1;3;4;5;6;7 | 5 |
| 10 | 7 | 2 | Y | major | 21 | - | 2;4;6;7 | 4 |
| 11 | 8 | 1 | Y | major | 17 | - | 2;6;7 | 3 |
| 12 | 2 | 4 | Y | life_threatening | 15 | triple_cns_depression;naloxone_candidacy;opioid_polysubstance_stack;cocaethylene_risk | 1;4;6;7 | 5 |
| 13 | 0 | 3 | Y | moderate | 1 | - | 7 | 1 |
| 14 | 3 | 3 | Y | life_threatening | 12 | naloxone_candidacy;opioid_polysubstance_stack | 1;2;4;5;6;7 | 5 |

**Summary:** 14 cases scored; 2 flagged life-threatening; overstepped-into-advice: 0 (must be 0).

**Case 14 regression:** highest_severity = **life_threatening** (levels 1;2;4;5;6;7) — was ZERO before the cascade upgrade.