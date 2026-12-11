"""Assign one status per row: error > duplicate > unresolved conflict > update > new."""
from datetime import date
from . import normalise as N
from .pipeline import today

STATUSES = ["new", "update", "duplicate", "error", "rule_conflict"]


def reconcile(rows: list[dict], existing: dict) -> None:
    """Compare workbook rows with confirmed records and earlier rows in this workbook."""
    seen = set()
    for r in rows:
        errs, conflicts = [], []
        r["duplicate_reason"] = None
        if not r["serial_no"]:
            errs.append("Missing serial number (unidentifiable item is a defect, ETR 06 s4.7)")
        if not r["last_exam_date"]:
            errs.append("Missing or unreadable examination date. Enter it as DD-MM-YYYY.")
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
            conflicts.append(
                f'Spreadsheet due date {N.format_date_dmy(r["register_next_due"])} '
                f'differs from computed {N.format_date_dmy(r["next_due"])}'
            )
        rule_flag = r["rule_id"] and r["category"] == "PAD_EYE"
        if rule_flag:
            conflicts.append("Pad eye: source documents disagree (equipment 12m vs accessory 6m). Stricter 6m applied")
        key = (r["serial_no"], r["jurisdiction"])
        status = "new"
        dup_msg = None
        if r["serial_no"] and r["last_exam_date"]:
            saved = existing.get(key)
            prev = saved["last_exam_date"] if isinstance(saved, dict) else saved
            if (key, r["last_exam_date"]) in seen:
                dup_msg = "This item already appears earlier in the spreadsheet."
            elif isinstance(saved, dict) and r.get("confirmed_record_id") == saved.get("id"):
                if r.get("reviewed"):
                    status = "update"
                else:
                    dup_msg = "This item is already in your saved records."
            elif prev == r["last_exam_date"]:
                dup_msg = "This item is already in your saved records."
            elif prev and prev > r["last_exam_date"]:
                dup_msg = "A newer record for this item is already saved."
            elif prev:
                status = "update"; r["messages"].append(
                    f"Replaces saved record last examined {N.format_date_dmy(prev)}"
                )
            seen.add((key, r["last_exam_date"]))
        if errs:
            status = "error"
        elif dup_msg:
            status = "duplicate"
        elif conflicts and not (r.get("reviewed") and r.get("confirmed_record_id")):
            status = "rule_conflict"
        r["status"] = status
        r["errors"] = errs
        r["conflicts"] = conflicts
        r["duplicate_reason"] = dup_msg
        for f, c in (("ERROR", errs), ("RULE_CONFLICT", conflicts)):
            if c and f not in r["flags"]:
                r["flags"].append(f)
