"""Assign one status per row: error > duplicate > rule_conflict > update > new. Pure code."""
from datetime import date
from .pipeline import today

STATUSES = ["new", "update", "duplicate", "error", "rule_conflict"]


def reconcile(rows: list[dict], existing: dict) -> None:
    """existing: {(serial, jurisdiction): last_exam_date_iso} from confirmed records."""
    seen = set()
    for r in rows:
        errs, conflicts = [], []
        if not r["serial_no"]:
            errs.append("Missing serial number (unidentifiable item is a defect, ETR 06 s4.7)")
        if not r["last_exam_date"]:
            errs.append(f'Missing or unreadable examination date ("{r.get("last_exam_raw","")}")')
        elif date.fromisoformat(r["last_exam_date"]) > today():
            errs.append("Examination date is in the future")
        if not r["jurisdiction"]:
            errs.append("Cannot tell Abu Dhabi / Dubai / RAK from the row - set it before confirming")
        if r["category"] == "REVIEW":
            errs.append("Needs a person to choose a category (no rule applies)")
        # conflicts with spreadsheet
        if r["interval_months"] and r["register_interval"] and r["register_interval"] != r["interval_months"]:
            conflicts.append(f'Spreadsheet says {r["register_interval"]} months, rule {r["rule_id"]} says {r["interval_months"]}')
        if r["next_due"] and r["register_next_due"] and r["register_next_due"] != r["next_due"]:
            conflicts.append(f'Spreadsheet due date {r["register_next_due"]} differs from computed {r["next_due"]}')
        rule_flag = r["rule_id"] and r["category"] == "PAD_EYE"
        if rule_flag:
            conflicts.append("Pad eye: source documents disagree (equipment 12m vs accessory 6m). Stricter 6m applied")
        key = (r["serial_no"], r["jurisdiction"])
        status = "new"
        dup_msg = None
        if r["serial_no"] and r["last_exam_date"]:
            prev = existing.get(key)
            if (key, r["last_exam_date"]) in seen:
                dup_msg = "Same serial and exam date appears earlier in this file"
            elif prev == r["last_exam_date"]:
                dup_msg = "Already saved with the same exam date"
            elif prev and prev > r["last_exam_date"]:
                dup_msg = f"Saved record has a newer examination ({prev})"
            elif prev:
                status = "update"; r["messages"].append(f"Replaces saved record last examined {prev}")
            seen.add((key, r["last_exam_date"]))
        if errs:
            status = "error"
        elif dup_msg:
            status = "duplicate"; r["messages"].append(dup_msg)
        elif conflicts:
            status = "rule_conflict"
        r["status"] = status
        r["errors"] = errs
        r["conflicts"] = conflicts
        for f, c in (("ERROR", errs), ("RULE_CONFLICT", conflicts)):
            if c and f not in r["flags"]:
                r["flags"].append(f)
