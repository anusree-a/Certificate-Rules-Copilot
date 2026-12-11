import csv, io, os, sqlite3
from pathlib import Path
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from . import db, rules, normalise as N
from .llm import LLM
from .classifier import classify_many, register_category_mismatch
from .mapper import map_columns, TARGETS, LABELS
from .parser import parse_workbook
from .pipeline import build_rows, apply_rules
from .reconcile import reconcile

app = FastAPI(title="KTrack Certificate Rules Copilot")
llm = LLM()
STATIC = Path(__file__).parent / "static"
SAMPLES = Path(os.getenv("SAMPLES_DIR", Path(__file__).resolve().parents[2] / "data"))


def _rows(bid):
    rows = db.load_staging(bid)
    reconcile(rows, db.existing_index())
    return rows


@app.get("/api/health")
def health():
    return {"llm": llm.info(), "cache_hits": llm.cache_hits, "calls": llm.calls}


@app.get("/api/llm_test")
def llm_test():
    """Live connectivity check (bypasses the cache) so the UI can show whether the AI is really working."""
    if not llm.enabled:
        return {"ok": False, "provider": llm.provider, "message": "AI is off (LLM_PROVIDER=heuristic). Using keyword rules."}
    try:
        out = llm._call("Reply with JSON only.", 'Return {"ok": true}')
        return {"ok": True, "provider": llm.provider, "model": llm.model, "message": "connected", "reply": out[:60]}
    except KeyError as e:
        return {"ok": False, "provider": llm.provider, "message": f"Missing setting {e} in .env"}
    except Exception as e:
        return {"ok": False, "provider": llm.provider, "message": f"{type(e).__name__}: {e}"[:300]}


@app.get("/api/meta")
def meta():
    return {"targets": TARGETS, "labels": LABELS, "categories": rules.category_labels(), "jurisdictions": rules.JURISDICTIONS,
            "samples": sorted(p.name for p in SAMPLES.glob("*.xlsx"))}


@app.get("/api/rules")
def get_rules():
    return rules.all_rules()


@app.post("/api/upload")
async def upload(file: UploadFile | None = File(None), sample: str = Form(""), default_jur: str = Form("")):
    if sample:
        p = SAMPLES / Path(sample).name
        if not p.exists():
            raise HTTPException(404, "sample not found")
        data, name = p.read_bytes(), p.name
    elif file:
        data, name = await file.read(), file.filename
    else:
        raise HTTPException(400, "no file")
    try:
        sheets = parse_workbook(data)
    except Exception as e:
        raise HTTPException(400, f"Could not read workbook: {e}")
    if not sheets:
        raise HTTPException(400, "No table with a header row found")
    mappings = {s["sheet"]: map_columns(s["headers"], [r["cells"] for r in s["rows"][:30]], llm) for s in sheets}
    bid = db.new_batch(name, default_jur or None, sheets, mappings)
    return {"batch_id": bid, "filename": name, "llm": llm.info(),
            "sheets": [{"sheet": s["sheet"], "title": s["title"], "n_rows": len(s["rows"]),
                        "sample": [r["cells"] for r in s["rows"][:3]], "mapping": mappings[s["sheet"]]} for s in sheets]}


class ProcessIn(BaseModel):
    mappings: dict


@app.post("/api/batches/{bid}/process")
def process(bid: str, body: ProcessIn):
    b = db.get_batch(bid)
    if not b:
        raise HTTPException(404)
    rows = build_rows(b["sheets"], body.mappings, llm, b["default_jur"])
    db.save_staging(bid, rows)
    return {"rows": _rows(bid), "llm": llm.info()}


@app.get("/api/batches/{bid}/rows")
def rows(bid: str):
    return {"rows": _rows(bid)}


class OverrideIn(BaseModel):
    serial_no: str | None = None
    description: str | None = None
    tag: str | None = None
    swl_raw: str | None = None
    site: str | None = None
    cert_no: str | None = None
    last_exam_date: str | None = None
    next_exam_date: str | None = None
    register_interval: str | None = None
    category: str | None = None
    jurisdiction: str | None = None


def _review_date(value, label):
    raw = N.clean_text(value)
    if raw and not N.is_dd_mm_yyyy(raw):
        raise HTTPException(400, f"Enter a valid {label} date in DD-MM-YYYY format")
    parsed = N.parse_date(raw)
    if raw and not parsed:
        raise HTTPException(400, f"Enter a valid {label} date in DD-MM-YYYY format")
    return raw, parsed.isoformat() if parsed else None


@app.post("/api/batches/{bid}/rows/{rid}/override")
def override(bid: str, rid: int, body: OverrideIn):
    rows = db.load_staging(bid)
    row = next((r for r in rows if r["id"] == rid), None)
    if not row:
        raise HTTPException(404)
    updates = body.model_dump(exclude_unset=True) if hasattr(body, "model_dump") else body.dict(exclude_unset=True)
    editable_fields = ("serial_no", "description", "tag", "swl_raw", "site", "cert_no", "last_exam_date",
                       "next_due_override", "register_interval", "category", "jurisdiction")
    before = {field: row.get(field) for field in editable_fields}
    detected_jurisdiction = None
    for field in ("description", "tag", "site", "cert_no"):
        if field in updates:
            row[field] = N.clean_text(updates[field])
    if "serial_no" in updates:
        row["serial_no"] = N.clean_serial(updates["serial_no"])
    if "swl_raw" in updates:
        row["swl_raw"] = N.clean_text(updates["swl_raw"])
        row["swl_kg"] = N.parse_swl_kg(row["swl_raw"])
    if "site" in updates:
        row["zone"] = N.detect_zone(row["site"])
        detected_jurisdiction = N.detect_jurisdiction(row["site"])
        if detected_jurisdiction:
            row.update(jurisdiction=detected_jurisdiction, jurisdiction_source="site")
    if "last_exam_date" in updates:
        raw, value = _review_date(updates["last_exam_date"], "examination")
        flags = []
        if raw:
            N.parse_date(raw, flags)
        row.update(
            last_exam_raw=raw,
            last_exam_date=value,
            last_exam_date_format_notice=N.date_format_notice(raw, field="Examination date"),
        )
        row["flags"] = [f for f in row["flags"] if f not in ("AMBIGUOUS_DATE", "MMDD_ASSUMED")] + flags
        row["messages"] = [m for m in row["messages"] if not m.startswith(("Date could", "Date only"))]
    if "next_exam_date" in updates:
        _, value = _review_date(updates["next_exam_date"], "next examination")
        row["next_due_override"] = value
    if "register_interval" in updates:
        raw_interval = N.clean_text(updates["register_interval"])
        interval = N.parse_months(raw_interval) if raw_interval else None
        if raw_interval and (interval is None or interval <= 0):
            raise HTTPException(400, "Invalid spreadsheet interval")
        row.update(register_interval=interval, register_interval_raw=raw_interval)
    category_manually_changed = False
    if "category" in updates:
        if updates["category"] not in rules.CATEGORIES:
            raise HTTPException(400, "bad category")
        if updates["category"] != before["category"]:
            row.update(category=updates["category"], category_confidence=1.0, category_reason="set by reviewer",
                       category_method="user", category_user=True)
            category_manually_changed = True
    if not category_manually_changed and row["description"] != before["description"] and not row["category_user"]:
        classification = classify_many([row["description"]], llm)[row["description"]]
        row.update(category=classification["category"], category_confidence=classification["confidence"],
                   category_reason=classification["reason"], category_method=classification["method"],
                   category_user=False)
        row["flags"] = [f for f in row["flags"] if f != "CLASSIFIER_DISAGREE"]
        row["messages"] = [m for m in row["messages"] if not m.startswith("LLM says")]
        keyword_category = classification.get("keyword_category")
        if keyword_category and keyword_category != classification["category"]:
            row["flags"].append("CLASSIFIER_DISAGREE")
            row["messages"].append(f'LLM says {classification["category"]}, keyword baseline says {keyword_category}')
    if "jurisdiction" in updates:
        requested_jurisdiction = updates["jurisdiction"] or None
        if requested_jurisdiction is not None and requested_jurisdiction not in rules.JURISDICTIONS:
            raise HTTPException(400, "bad jurisdiction")
        if requested_jurisdiction != before["jurisdiction"]:
            row.update(jurisdiction=requested_jurisdiction,
                       jurisdiction_source="reviewer" if requested_jurisdiction else None)
        elif detected_jurisdiction:
            row.update(jurisdiction=detected_jurisdiction, jurisdiction_source="site")
    row["category_mismatch"] = register_category_mismatch(
        row.get("spreadsheet_category_raw", ""), row["category"]
    )
    apply_rules(row)
    changed = any(row.get(field) != before[field] for field in editable_fields)
    if changed:
        row["reviewed"] = True
    db.update_staging([row])
    return {"rows": _rows(bid), "changed": changed}


class ConfirmIn(BaseModel):
    row_ids: list[int]


@app.post("/api/batches/{bid}/confirm")
def confirm(bid: str, body: ConfirmIn):
    rows = _rows(bid)
    selected_ids = set(body.row_ids)
    ok = [
        r for r in rows
        if r["id"] in selected_ids
        and (
            r["status"] in ("new", "update", "rule_conflict")
        )
    ]
    skipped = len([i for i in body.row_ids]) - len(ok)
    for row in ok:
        row["reviewed"] = True
    try:
        n = db.commit(ok, bid)
    except sqlite3.IntegrityError:
        raise HTTPException(
            409,
            "Another confirmed record already uses this serial number and jurisdiction.",
        )
    db.update_staging(ok)
    return {"saved": n, "skipped": skipped, "rows": _rows(bid)}


@app.get("/api/records")
def records():
    rows = db.list_records()
    for row in rows:
        if not row.get("rule_sources") and row.get("category") and row.get("jurisdiction"):
            rule = rules.get_rule(row["category"], row["jurisdiction"])
            if rule:
                row["rule_sources"] = rule.sources
    return rows


@app.delete("/api/records/{record_id}")
def delete_record(record_id: int):
    if not db.delete_record(record_id):
        raise HTTPException(404, "Record not found")
    return {"ok": True}


@app.get("/api/records.csv")
def records_csv():
    cols = ["Category", "Tag", "Item", "Serial", "Capacity", "Site", "Inspected On",
            "Rule Interval (months)", "Spreadsheet Interval", "Cert No.", "Next Exam Date"]
    buf = io.StringIO(); w = csv.DictWriter(buf, cols, extrasaction="ignore"); w.writeheader()
    def iso_date(value):
        parsed = N.parse_date(value)
        return parsed.isoformat() if parsed else ""

    for row in db.list_records():
        w.writerow({
            "Category": row.get("category"),
            "Tag": row.get("tag"),
            "Item": row.get("description"),
            "Serial": row.get("serial_no"),
            "Capacity": row.get("swl_raw"),
            "Site": row.get("site"),
            "Inspected On": iso_date(row.get("last_exam_date")),
            "Rule Interval (months)": row.get("interval_months"),
            "Spreadsheet Interval": row.get("register_interval_raw") or row.get("register_interval"),
            "Cert No.": row.get("cert_no"),
            "Next Exam Date": iso_date(row.get("next_due")),
        })
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="ktrack-records.csv"'},
    )


@app.post("/api/reset")
def reset():
    db.reset(); return {"ok": True}


@app.delete("/api/batches/{bid}")
def delete_batch(bid: str):
    db.delete_batch(bid)
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
