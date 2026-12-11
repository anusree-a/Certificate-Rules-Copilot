"""Raw sheet rows -> staged rows: normalise -> classify (LLM/keyword) -> rules engine (code) -> reconcile."""
from datetime import date
import os
from . import normalise as N
from .classifier import classify_many, register_category_mismatch
from .rules import get_rule, compute, JURISDICTIONS

LOW_CONF = 0.7


def today() -> date:
    return date.fromisoformat(os.environ["TODAY"]) if os.getenv("TODAY") else date.today()


def build_rows(sheets: list[dict], mappings: dict, llm, default_jur: str | None) -> list[dict]:
    staged = []
    for sh in sheets:
        mp = {m["target"]: m["source"] for m in mappings[sh["sheet"]] if m.get("target")}
        for r in sh["rows"]:
            g = lambda t: r["cells"].get(mp[t]) if t in mp else None
            date_formats = r.get("date_formats", {})
            flags, msgs = [], []
            desc = N.clean_text(g("description")) or N.clean_text(g("tag"))
            row = {"sheet": sh["sheet"], "row_no": r["row_no"], "tag": N.clean_text(g("tag")), "description": desc,
                   "serial_no": N.clean_serial(g("serial_no")), "swl_raw": N.clean_text(g("swl")),
                   "swl_kg": N.parse_swl_kg(g("swl")), "site": N.clean_text(g("site")), "cert_no": N.clean_text(g("cert_no")),
                   "spreadsheet_category_raw": N.clean_text(g("category")),
                   "inspector": N.clean_text(g("inspector")), "result": N.clean_text(g("result")),
                   "notes": N.clean_text(g("notes")), "owner": N.clean_text(g("owner")),
                   "raw": {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in r["cells"].items()}}
            exam_raw = g("last_exam_date")
            d = N.parse_date(exam_raw, flags)
            row["last_exam_date"] = d.isoformat() if d else None
            row["last_exam_raw"] = N.clean_text(exam_raw)
            row["last_exam_date_format_notice"] = N.date_format_notice(
                exam_raw, date_formats.get(mp.get("last_exam_date")), "Examination date"
            )
            row["register_interval"] = N.parse_months(g("register_interval")) if g("register_interval") not in (None, "") else None
            row["register_interval_raw"] = N.clean_text(g("register_interval"))
            due_raw = g("register_next_due")
            rn = N.parse_date(due_raw, [])
            row["register_next_due"] = rn.isoformat() if rn else None
            row["register_next_due_raw"] = N.clean_text(due_raw)
            row["register_next_due_format_notice"] = N.date_format_notice(
                due_raw, date_formats.get(mp.get("register_next_due")), "Due date in spreadsheet"
            )
            # jurisdiction: emirate col > site > sheet title > user default
            jur, src = None, None
            for text, label in ((g("emirate"), "emirate column"), (g("site"), "site"), (sh["title"], "sheet title")):
                jur = N.detect_unique_jurisdiction(text) if label == "sheet title" else N.detect_jurisdiction(text)
                if jur:
                    src = label; break
            if not jur and default_jur in JURISDICTIONS:
                jur, src = default_jur, "upload default"
            row.update(jurisdiction=jur, jurisdiction_source=src,
                       zone=N.detect_zone(f'{row["site"]} {g("emirate") or ""}'), flags=flags, messages=msgs)
            if src in ("sheet title", "upload default"):
                flags.append("JURISDICTION_ASSUMED"); msgs.append(f"Jurisdiction taken from {src}")
            staged.append(row)
    cls = classify_many([r["description"] for r in staged], llm)
    for row in staged:
        c = cls[row["description"]]
        row["category_mismatch"] = register_category_mismatch(
            row["spreadsheet_category_raw"], c["category"]
        )
        row.update(category=c["category"], category_confidence=c["confidence"], category_reason=c["reason"],
                   category_method=c["method"], category_user=False)
        if c.get("keyword_category") and c["keyword_category"] != c["category"]:
            row["flags"].append("CLASSIFIER_DISAGREE")
            row["messages"].append(f'LLM says {c["category"]}, keyword baseline says {c["keyword_category"]}')
        apply_rules(row)
    return staged


def apply_rules(row: dict) -> None:
    """(Re)compute everything that depends on category/jurisdiction. Code only."""
    keep = {"AMBIGUOUS_DATE", "MMDD_ASSUMED", "JURISDICTION_ASSUMED", "CLASSIFIER_DISAGREE"}
    row["flags"] = [f for f in row["flags"] if f in keep]
    row["messages"] = [m for m in row["messages"] if m.startswith(("Jurisdiction taken", "LLM says"))]
    for k in ("rule_id", "rule_source", "rule_url", "rule_sources", "rule_note", "rule_confidence", "interval_months", "next_due", "next_load_test_due"):
        row[k] = None
    if row["category_confidence"] < LOW_CONF and not row["category_user"]:
        row["flags"].append("LOW_CONFIDENCE"); row["messages"].append(f'Low classification confidence ({row["category_confidence"]:.2f})')
    rule = get_rule(row["category"], row["jurisdiction"]) if row["jurisdiction"] else None
    if rule and row["last_exam_date"]:
        out = compute(date.fromisoformat(row["last_exam_date"]), rule)
        row.update(rule_id=rule.rule_id, rule_source=rule.source, rule_url=rule.url, rule_sources=rule.sources, rule_note=rule.note,
                   rule_confidence=rule.confidence, interval_months=rule.interval_months,
                   next_due=out["next_due"].isoformat(),
                   next_load_test_due=out["next_load_test_due"].isoformat() if out["next_load_test_due"] else None)
    elif rule:
        row.update(rule_id=rule.rule_id, rule_source=rule.source, rule_url=rule.url, rule_sources=rule.sources, rule_note=rule.note,
                   rule_confidence=rule.confidence, interval_months=rule.interval_months)
    if row.get("next_due_override"):
        row["next_due"] = row["next_due_override"]
