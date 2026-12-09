# Evaluation report

Rows: 42 hand-labelled (labels derived from the research memo, not from the code).
Date computed by code; today-independent. Provider: **heuristic** (none); LLM calls 0, cache hits 0.

| System | Category acc. | Jurisdiction acc. | Next-due acc. |
|---|---|---|---|
| Keyword baseline | 95.2% | 100.0% | 95.2% |

## Per-category recall (main system)
| Category | Rows | Correct |
|---|---|---|
| ACCESSORY | 11 | 11 |
| MANUAL_APPLIANCE | 9 | 8 |
| PAD_EYE | 3 | 3 |
| PERSON_LIFTING | 6 | 6 |
| POWERED_APPLIANCE | 7 | 6 |
| REVIEW | 3 | 3 |
| VAR_RADIUS_CRANE | 3 | 3 |

## Top failure patterns (expected -> predicted)
| Count | Expected | Predicted | Examples |
|---|---|---|---|
| 1 | POWERED_APPLIANCE | REVIEW | رافعة شوكية 7 طن |
| 1 | MANUAL_APPLIANCE | REVIEW | Tirfer 1.6T |

## Date-only failures (category right, date wrong): 0

## Every failing row
| id | description | expected | predicted | due exp/got |
|---|---|---|---|---|
| 38 | رافعة شوكية 7 طن | POWERED_APPLIANCE | REVIEW | 2027-07-05 / - |
| 41 | Tirfer 1.6T | MANUAL_APPLIANCE | REVIEW | 2027-03-07 / - |