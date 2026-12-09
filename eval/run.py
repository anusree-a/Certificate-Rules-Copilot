"""Evaluation: category / jurisdiction / due-date accuracy on hand-labelled rows.
Usage: python eval/run.py [--provider gemini|groq|ollama|heuristic] [--offline]
Due date is computed by the SAME code path as the app (normalise -> classify -> rules engine)."""
import argparse, collections, csv, os, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import normalise as N, rules                    # noqa: E402
from app.classifier import classify_many, keyword_classify  # noqa: E402
from app.llm import LLM                                  # noqa: E402


def predict(row, cls):
    flags = []
    raw = row["last_exam_raw"]
    d = N.parse_date(int(raw) if raw.isdigit() and len(raw) == 5 else raw, flags)
    jur = N.detect_jurisdiction(row["site"])
    cat = cls["category"]
    rule = rules.get_rule(cat, jur) if jur else None
    due = rules.compute(d, rule)["next_due"].isoformat() if (d and rule) else ""
    return cat, jur, due


def evaluate(rows, llm):
    cls = classify_many([r["description"] for r in rows], llm)
    res = []
    for r in rows:
        cat, jur, due = predict(r, cls[r["description"]])
        res.append({**r, "pred_category": cat, "pred_jurisdiction": jur or "", "pred_due": due,
                    "cat_ok": cat == r["expected_category"], "jur_ok": (jur or "") == r["expected_jurisdiction"],
                    "due_ok": due == r["expected_next_due"], "method": cls[r["description"]]["method"]})
    return res


def summary(res):
    n = len(res)
    pct = lambda k: 100 * sum(r[k] for r in res) / n
    return pct("cat_ok"), pct("jur_ok"), pct("due_ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default=os.getenv("LLM_PROVIDER", "heuristic"))
    ap.add_argument("--offline", action="store_true", help="use cached LLM answers only (no network)")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(ROOT / "eval/labelled.csv", encoding="utf-8")))
    base = evaluate(rows, LLM("heuristic"))
    llm = LLM(a.provider, cache_path=ROOT / "eval/llm_cache.json", offline=a.offline)
    main_res = evaluate(rows, llm) if llm.enabled else base
    out = [f"# Evaluation report\n\nRows: {len(rows)} hand-labelled (labels derived from the research memo, not from the code).",
           f"Date computed by code; today-independent. Provider: **{llm.provider}** ({llm.model}); "
           f"LLM calls {llm.calls}, cache hits {llm.cache_hits}.\n" + (f"LLM note: `{llm.last_error}`\n" if llm.last_error else ""),
           "| System | Category acc. | Jurisdiction acc. | Next-due acc. |", "|---|---|---|---|",
           "| Keyword baseline | %.1f%% | %.1f%% | %.1f%% |" % summary(base)]
    if llm.enabled:
        out.append("| %s | %.1f%% | %.1f%% | %.1f%% |" % ((llm.provider + " + keyword fallback",) + summary(main_res)))
    out += ["", "## Per-category recall (main system)", "| Category | Rows | Correct |", "|---|---|---|"]
    by = collections.defaultdict(lambda: [0, 0])
    for r in main_res:
        by[r["expected_category"]][0] += 1; by[r["expected_category"]][1] += r["cat_ok"]
    out += [f"| {c} | {t} | {k} |" for c, (t, k) in sorted(by.items())]
    conf = collections.Counter((r["expected_category"], r["pred_category"]) for r in main_res if not r["cat_ok"])
    out += ["", "## Top failure patterns (expected -> predicted)", "| Count | Expected | Predicted | Examples |", "|---|---|---|---|"]
    for (e, p), c in conf.most_common(6):
        ex = ", ".join(r["description"] for r in main_res if (r["expected_category"], r["pred_category"]) == (e, p))[:90]
        out.append(f"| {c} | {e} | {p} | {ex} |")
    if not conf:
        out.append("| 0 | - | - | no category errors |")
    date_only = [r for r in main_res if r["cat_ok"] and not r["due_ok"]]
    out += ["", f"## Date-only failures (category right, date wrong): {len(date_only)}"]
    out += [f"- #{r['id']} {r['description']} raw `{r['last_exam_raw']}` expected {r['expected_next_due'] or '-'} got {r['pred_due'] or '-'}" for r in date_only]
    out += ["", "## Every failing row", "| id | description | expected | predicted | due exp/got |", "|---|---|---|---|---|"]
    out += [f"| {r['id']} | {r['description']} | {r['expected_category']} | {r['pred_category']} | {r['expected_next_due'] or '-'} / {r['pred_due'] or '-'} |"
            for r in main_res if not (r["cat_ok"] and r["jur_ok"] and r["due_ok"])]
    text = "\n".join(out)
    (ROOT / "eval/report.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
