"""Rules engine. Pure code, no LLM. Intervals come from rules.yaml only."""
from dataclasses import dataclass, asdict
from datetime import date
from pathlib import Path
from dateutil.relativedelta import relativedelta
import yaml

_DATA = yaml.safe_load((Path(__file__).parent / "rules.yaml").read_text())
CATEGORIES = list(_DATA["categories"])
JURISDICTIONS = {k: v["name"] for k, v in _DATA["jurisdictions"].items()}


@dataclass
class Rule:
    rule_id: str
    category: str
    jurisdiction: str
    interval_months: int
    load_test_months: int | None
    source: str
    url: str
    sources: list[dict]
    confidence: str
    note: str
    flag_conflict: bool


def get_rule(category: str, jurisdiction: str) -> Rule | None:
    cat = _DATA["categories"].get(category)
    j = _DATA["jurisdictions"].get(jurisdiction)
    if not cat or not j or jurisdiction not in cat["rules"]:
        return None
    r = cat["rules"][jurisdiction]
    sources = [
        {"tag": tag, **_DATA["sources"][tag]}
        for tag in r.get("source_tags", [])
    ]
    return Rule(f'{j["code"]}-{category}-{r["interval_months"]}M', category, jurisdiction, r["interval_months"],
                r.get("load_test_months"), r["source"], r["url"], sources, r.get("confidence", "medium"),
                r.get("note", ""), bool(r.get("flag_conflict")))


def compute(last_exam: date, rule: Rule) -> dict:
    nxt = last_exam + relativedelta(months=rule.interval_months)
    lt = last_exam + relativedelta(months=rule.load_test_months) if rule.load_test_months else None
    return {"next_due": nxt, "next_load_test_due": lt}


def all_rules() -> list[dict]:
    out = []
    for c, cat in _DATA["categories"].items():
        for j in cat["rules"]:
            out.append(asdict(get_rule(c, j)))
    return out


def category_labels() -> dict:
    return {c: v["label"] for c, v in _DATA["categories"].items()}
