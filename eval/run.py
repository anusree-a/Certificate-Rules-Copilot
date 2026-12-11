"""Evaluation.
Part A (main): runs the FULL importer (parse -> column mapping -> classify -> rules -> status) on the real messy Excel file(s)
               named in eval/answer_key.csv and compares every keyed row with the hand-written answers.
Part B (quick): eval/labelled.csv - single descriptions, no Excel file.
Usage: python eval/run.py [--provider gemini|groq|ollama|heuristic] [--offline]"""
import argparse, calendar, collections, csv, os, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["TODAY"] = "2026-12-10"   # fixed so results never change with the real date (one key row is a future date)
from app import normalise as N, rules                                  # noqa: E402
from app.classifier import classify_many                               # noqa: E402
from app.llm import LLM                                                # noqa: E402
from app.mapper import map_columns                                     # noqa: E402
from app.parser import parse_workbook                                  # noqa: E402
from app.pipeline import build_rows                                    # noqa: E402
from app.reconcile import reconcile                                    # noqa: E402

FIELDS = [("category", "expected_category", "category"), ("jurisdiction", "expected_jurisdiction", "jurisdiction"),
          ("last_exam", "expected_last_exam", "last_exam_date"), ("next_due", "expected_next_due", "next_due"),
          ("status", "expected_status", "status")]

# Independent memo-derived oracle. Do not import the production rules table here.
MEMO_INTERVALS = {
    "PERSON_LIFTING": {"abu_dhabi": 6, "dubai": 6, "rak": 6},
    "ACCESSORY": {"abu_dhabi": 6, "dubai": 6, "rak": 6},
    "PAD_EYE": {"abu_dhabi": 6, "dubai": 6, "rak": 6},
    "MANUAL_APPLIANCE": {"abu_dhabi": 12, "dubai": 6, "rak": 12},
    "POWERED_APPLIANCE": {"abu_dhabi": 12, "dubai": 12, "rak": 12},
    "VAR_RADIUS_CRANE": {"abu_dhabi": 12, "dubai": 12, "rak": 12},
}


def memo_reference_due(category, jurisdiction, last_exam):
    interval = MEMO_INTERVALS.get(category, {}).get(jurisdiction)
    if not interval or not last_exam:
        return ""
    examined = date.fromisoformat(last_exam)
    month_index = examined.month - 1 + interval
    year = examined.year + month_index // 12
    month = month_index % 12 + 1
    day = min(examined.day, calendar.monthrange(year, month)[1])
    return date(year, month, day).isoformat()


def check_due_labels(rows, category_field, jurisdiction_field, exam_field, due_field, exam_is_raw=False):
    for row in rows:
        exam = row[exam_field]
        if exam_is_raw:
            if exam.isdigit() and len(exam) == 5:
                exam = int(exam)
            parsed = N.parse_date(exam, [])
            exam = parsed.isoformat() if parsed else ""
        expected = memo_reference_due(
            row[category_field], row[jurisdiction_field], exam
        )
        if expected != row[due_field]:
            raise ValueError(
                f"Due-date label mismatch for row {row.get('row_no', row.get('id'))}: "
                f"CSV has {row[due_field] or '-'}, memo reference gives {expected or '-'}."
            )


def load_hand_labels(path, required_columns, identity_columns):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing_columns = set(required_columns) - set(reader.fieldnames or [])
        if missing_columns:
            raise ValueError(f"{path.name} is missing columns: {', '.join(sorted(missing_columns))}")
        rows = list(reader)
    if len(rows) < 30:
        raise ValueError(f"{path.name} has {len(rows)} labelled rows; at least 30 are required.")
    identities = [tuple(row[c] for c in identity_columns) for row in rows]
    if len(identities) != len(set(identities)):
        raise ValueError(f"{path.name} contains duplicate row identities.")
    return rows


# ---------------- Part A: full pipeline on real Excel files ----------------
def run_files(key, llm):
    out, maps = {}, {}
    for f in sorted({k["file"] for k in key}):
        sheets = parse_workbook((ROOT / "eval/registers" / f).read_bytes())
        mp = {s["sheet"]: map_columns(s["headers"], [r["cells"] for r in s["rows"][:30]], llm) for s in sheets}
        rows = build_rows(sheets, mp, llm, None)
        reconcile(rows, {})                      # empty database: status depends only on the file itself
        for r in rows:
            out[(f, r["sheet"], r["row_no"])] = r
        maps[f] = mp
    res = []
    for k in key:
        r = out.get((k["file"], k["sheet"], int(k["row_no"])))
        if r is None:
            res.append({**k, "missing": True, **{f"ok_{n}": False for n, _, _ in FIELDS}}); continue
        d = {**k, "missing": False, "desc": r["description"]}
        for name, exp, got in FIELDS:
            g = r.get(got) or ""
            d[f"got_{name}"] = g; d[f"ok_{name}"] = g == (k[exp] or "")
        res.append(d)
    return res, maps


def pct(res, name):
    return 100 * sum(r[f"ok_{name}"] for r in res) / len(res)


def part_a(key, llm, base_res):
    check_due_labels(
        key, "expected_category", "expected_jurisdiction", "expected_last_exam",
        "expected_next_due",
    )
    res, maps = run_files(key, llm)
    lines = ["## A. Full-pipeline test on the real messy Excel file", "",
             f"{len(key)} hand-labelled rows from `{', '.join(sorted({k['file'] for k in key}))}`. The importer reads the file, maps the columns, "
             "classifies each item, applies the rules and assigns a status. Status is judged on an empty database. "
             "Expected due dates are cross-checked against an independent calculator transcribed from the research memo.", "",
             "| System | Category | Jurisdiction | Last exam date | **Next due** | Status |", "|---|---|---|---|---|---|"]
    row = lambda label, rs: f"| {label} | " + " | ".join(("**%.1f%%**" if n == "next_due" else "%.1f%%") % pct(rs, n) for n, _, _ in FIELDS) + " |"
    lines.append(row("Keyword/regex baseline (no AI)", base_res))
    if llm.enabled:
        lines.append(row(f"{llm.provider} + fallback", res))
    lines += ["", "### Column mapping found (main system)"]
    for f, mp in maps.items():
        for sheet, m in mp.items():
            lines.append(f"- `{f}` / {sheet}: " + "; ".join(f"{x['source']} → {x['target'] or '(ignored)'}" for x in m))
    fails = [r for r in res if not all(r[f"ok_{n}"] for n, _, _ in FIELDS)]
    pat = collections.Counter()
    for r in res:
        for n, _, _ in FIELDS:
            if not r[f"ok_{n}"] and not r["missing"]:
                pat[(n, r[f"expected_{n}"] or "-", r[f"got_{n}"] or "-")] += 1
    lines += ["", "### Top failure patterns (field: expected → got)", "| Count | Field | Expected | Got |", "|---|---|---|---|"]
    lines += [f"| {c} | {n} | {e} | {g} |" for (n, e, g), c in pat.most_common(8)] or ["| 0 | - | - | none |"]
    lines += ["", f"### Every row with at least one wrong field ({len(fails)} of {len(res)})",
              "| row | item | field | expected | got |", "|---|---|---|---|---|"]
    for r in fails:
        for n, _, _ in FIELDS:
            if not r[f"ok_{n}"]:
                lines.append(f"| {r['row_no']} | {r.get('desc','(row not found)')} | {n} | {r[f'expected_{n}'] or '-'} | {r.get(f'got_{n}','-') or '-'} |")
    unclassified = [
        r for r in res
        if not r["missing"] and r["expected_category"] != "REVIEW" and r["got_category"] == "REVIEW"
    ]
    if unclassified:
        examples = ", ".join(f"row {r['row_no']}: {r['desc']}" for r in unclassified[:5])
        due_misses = sum(not r["ok_next_due"] for r in unclassified)
        lines += ["", "### Failure interpretation",
                  f"- The system returned `REVIEW` for {len(unclassified)} labelled equipment items ({examples}). "
                  f"Without a usable category, the rules engine cannot calculate their due dates; {due_misses} due-date "
                  "labels were missed in these rows, and they also affected status accuracy."]
    return lines, res


# ---------------- Part B: single-description quick set ----------------
def part_b(llm, base_llm):
    path = ROOT / "eval/labelled.csv"
    rows = load_hand_labels(
        path,
        ["id", "description", "site", "last_exam_raw", "expected_category",
         "expected_jurisdiction", "expected_next_due"],
        ["id"],
    )
    check_due_labels(
        rows, "expected_category", "expected_jurisdiction", "last_exam_raw",
        "expected_next_due", exam_is_raw=True,
    )

    def ev(l):
        cls = classify_many([r["description"] for r in rows], l); res = []
        for r in rows:
            raw = r["last_exam_raw"]
            d = N.parse_date(int(raw) if raw.isdigit() and len(raw) == 5 else raw, [])
            jur = N.detect_jurisdiction(r["site"]); cat = cls[r["description"]]["category"]
            rule = rules.get_rule(cat, jur) if jur else None
            due = rules.compute(d, rule)["next_due"].isoformat() if (d and rule) else ""
            res.append({**r, "pred_category": cat, "ok_category": cat == r["expected_category"], "ok_next_due": due == r["expected_next_due"], "pred_due": due})
        return res
    b = ev(base_llm); m = ev(llm) if llm.enabled else b
    lines = ["", "## B. Quick set (eval/labelled.csv, single descriptions, no Excel file)", "",
             f"{len(rows)} hand-labelled rows; due-date labels are cross-checked against the independent memo calculator.", "",
             "| System | Category | Next due |", "|---|---|---|",
             f"| Keyword baseline | {pct(b,'category'):.1f}% | {pct(b,'next_due'):.1f}% |"]
    if llm.enabled:
        lines.append(f"| {llm.provider} + fallback | {pct(m,'category'):.1f}% | {pct(m,'next_due'):.1f}% |")
    patterns = collections.Counter()
    for r in m:
        if not r["ok_category"]:
            patterns[("category", r["expected_category"] or "-", r["pred_category"] or "-")] += 1
        if not r["ok_next_due"]:
            patterns[("next due", r["expected_next_due"] or "-", r["pred_due"] or "-")] += 1
    lines += ["", "### Top failure patterns (category and due date)",
              "| Count | Field | Expected | Got |", "|---|---|---|---|"]
    lines += [f"| {count} | {field} | {expected} | {got} |"
              for (field, expected, got), count in patterns.most_common(8)] or ["| 0 | - | - | none |"]
    bad = [r for r in m if not (r["ok_category"] and r["ok_next_due"])]
    lines += ["", f"### Rows with a category or due-date error ({len(bad)} of {len(m)})",
              "| Row | Item | Field | Expected | Got |", "|---|---|---|---|---|"]
    for r in bad:
        if not r["ok_category"]:
            lines.append(f"| {r['id']} | {r['description']} | category | {r['expected_category']} | {r['pred_category']} |")
        if not r["ok_next_due"]:
            lines.append(f"| {r['id']} | {r['description']} | next due | {r['expected_next_due'] or '-'} | {r['pred_due'] or '-'} |")
    unclassified = [
        r for r in m
        if r["expected_category"] != "REVIEW" and r["pred_category"] == "REVIEW"
    ]
    if unclassified:
        examples = ", ".join(f"#{r['id']} {r['description']}" for r in unclassified)
        lines += ["", "### Failure interpretation",
                  f"- The system returned `REVIEW` for {len(unclassified)} labelled equipment descriptions: {examples}. "
                  "These classification misses also prevent the rules engine from calculating the expected due dates."]
    return lines


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default=os.getenv("LLM_PROVIDER", "heuristic"))
    ap.add_argument("--offline", action="store_true", help="use cached LLM answers only (no network)")
    a = ap.parse_args()
    key_path = ROOT / "eval/answer_key.csv"
    key = load_hand_labels(
        key_path,
        ["file", "sheet", "row_no", *[expected for _, expected, _ in FIELDS]],
        ["file", "sheet", "row_no"],
    )
    base = LLM("heuristic")
    llm = LLM(a.provider, cache_path=ROOT / "eval/llm_cache.json", offline=a.offline)
    base_res, _ = run_files(key, base)
    la, _ = part_a(key, llm, base_res)
    lb = part_b(llm, base)
    if not llm.enabled:
        provider_note = "No LLM provider was enabled; this run measures the keyword/regex fallback."
    elif a.offline and llm.calls == 0 and llm.cache_hits == 0:
        provider_note = "No cached LLM answers were available; this run measures fallback behavior, not LLM accuracy."
    else:
        provider_note = ""
    head = ["# Evaluation report", "",
            f"Provider: **{llm.provider}** ({llm.model}) - LLM calls {llm.calls}, cache hits {llm.cache_hits}. Evaluation date fixed at 2026-12-10.",
            provider_note,
            (f"LLM note: `{llm.last_error}`" if llm.last_error else ""), ""]
    text = "\n".join(head + la + lb)
    (ROOT / "eval/report.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()