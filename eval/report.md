# Evaluation report

Provider: **heuristic** (none) - LLM calls 0, cache hits 0. Evaluation date fixed at 2026-12-10.
No LLM provider was enabled; this run measures the keyword/regex fallback.


## A. Full-pipeline test on the real messy Excel file

40 hand-labelled rows from `register_1_falcon_offshore_mixed.xlsx`. The importer reads the file, maps the columns, classifies each item, applies the rules and assigns a status. Status is judged on an empty database. Expected due dates are cross-checked against an independent calculator transcribed from the research memo.

| System | Category | Jurisdiction | Last exam date | **Next due** | Status |
|---|---|---|---|---|---|
| Keyword/regex baseline (no AI) | 90.0% | 100.0% | 100.0% | **90.0%** | 90.0% |

### Column mapping found (main system)
- `register_1_falcon_offshore_mixed.xlsx` / Register: No. → (ignored); Tag No → tag; Equipment Details → description; S/N → serial_no; Rating → swl; Location / Yard → site; Date Tested → last_exam_date; Due → register_next_due; Freq → register_interval; Comments → notes

### Top failure patterns (field: expected → got)
| Count | Field | Expected | Got |
|---|---|---|---|
| 4 | status | new | error |
| 2 | category | ACCESSORY | REVIEW |
| 1 | category | MANUAL_APPLIANCE | REVIEW |
| 1 | next_due | 2027-02-18 | - |
| 1 | next_due | 2026-08-19 | - |
| 1 | category | PERSON_LIFTING | REVIEW |
| 1 | next_due | 2026-08-20 | - |
| 1 | next_due | 2026-08-21 | - |

### Every row with at least one wrong field (4 of 40)
| row | item | field | expected | got |
|---|---|---|---|---|
| 43 | C/B 2T | category | MANUAL_APPLIANCE | REVIEW |
| 43 | C/B 2T | next_due | 2027-02-18 | - |
| 43 | C/B 2T | status | new | error |
| 44 | Wire rope slng 10m | category | ACCESSORY | REVIEW |
| 44 | Wire rope slng 10m | next_due | 2026-08-19 | - |
| 44 | Wire rope slng 10m | status | new | error |
| 45 | Crew transfer basket | category | PERSON_LIFTING | REVIEW |
| 45 | Crew transfer basket | next_due | 2026-08-20 | - |
| 45 | Crew transfer basket | status | new | error |
| 46 | Strop 3T | category | ACCESSORY | REVIEW |
| 46 | Strop 3T | next_due | 2026-08-21 | - |
| 46 | Strop 3T | status | new | error |

### Failure interpretation
- The system returned `REVIEW` for 4 labelled equipment items (row 43: C/B 2T, row 44: Wire rope slng 10m, row 45: Crew transfer basket, row 46: Strop 3T). Without a usable category, the rules engine cannot calculate their due dates; 4 due-date labels were missed in these rows, and they also affected status accuracy.

## B. Quick set (eval/labelled.csv, single descriptions, no Excel file)

42 hand-labelled rows; due-date labels are cross-checked against the independent memo calculator.

| System | Category | Next due |
|---|---|---|
| Keyword baseline | 95.2% | 95.2% |

### Top failure patterns (category and due date)
| Count | Field | Expected | Got |
|---|---|---|---|
| 1 | category | POWERED_APPLIANCE | REVIEW |
| 1 | next due | 2027-07-05 | - |
| 1 | category | MANUAL_APPLIANCE | REVIEW |
| 1 | next due | 2027-03-07 | - |

### Rows with a category or due-date error (2 of 42)
| Row | Item | Field | Expected | Got |
|---|---|---|---|---|
| 38 | رافعة شوكية 7 طن | category | POWERED_APPLIANCE | REVIEW |
| 38 | رافعة شوكية 7 طن | next due | 2027-07-05 | - |
| 41 | Tirfer 1.6T | category | MANUAL_APPLIANCE | REVIEW |
| 41 | Tirfer 1.6T | next due | 2027-03-07 | - |

### Failure interpretation
- The system returned `REVIEW` for 2 labelled equipment descriptions: #38 رافعة شوكية 7 طن, #41 Tirfer 1.6T. These classification misses also prevent the rules engine from calculating the expected due dates.
