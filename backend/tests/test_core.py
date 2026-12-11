import os, tempfile
os.environ["DB_PATH"] = tempfile.mktemp(suffix=".db")
os.environ["LLM_PROVIDER"] = "heuristic"
os.environ["TODAY"] = "2026-12-09"
from datetime import date
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app import rules, normalise as N
from app.main import app

# Expected intervals written by hand from the research memo (NOT read from rules.yaml)
EXPECTED = {
    "PERSON_LIFTING": dict(abu_dhabi=6, dubai=6, rak=6), "ACCESSORY": dict(abu_dhabi=6, dubai=6, rak=6),
    "PAD_EYE": dict(abu_dhabi=6, dubai=6, rak=6), "MANUAL_APPLIANCE": dict(abu_dhabi=12, dubai=6, rak=12),
    "POWERED_APPLIANCE": dict(abu_dhabi=12, dubai=12, rak=12), "VAR_RADIUS_CRANE": dict(abu_dhabi=12, dubai=12, rak=12)}


@pytest.mark.parametrize("cat", EXPECTED)
@pytest.mark.parametrize("jur", ["abu_dhabi", "dubai", "rak"])
def test_every_rule_cell(cat, jur):
    r = rules.get_rule(cat, jur)
    assert r.interval_months == EXPECTED[cat][jur] and r.source and r.url


def test_review_has_no_rule():
    assert rules.get_rule("REVIEW", "dubai") is None


def test_category_options_match_research_memo_groups():
    assert set(rules.CATEGORIES) == set(EXPECTED) | {"REVIEW"}


def test_misc_tackle_is_classified_as_low_confidence_accessory():
    from app.classifier import keyword_classify

    result = keyword_classify("misc tackle")
    assert result["category"] == "ACCESSORY"
    assert result["confidence"] < 0.7


def test_month_end_and_load_test():
    r = rules.get_rule("PERSON_LIFTING", "abu_dhabi")
    assert rules.compute(date(2026, 8, 31), r)["next_due"] == date(2027, 2, 28)
    c = rules.get_rule("VAR_RADIUS_CRANE", "abu_dhabi")
    assert rules.compute(date(2026, 8, 3), c)["next_load_test_due"] == date(2030, 8, 3)
    assert rules.compute(date(2026, 8, 3), rules.get_rule("VAR_RADIUS_CRANE", "dubai"))["next_load_test_due"] is None


@pytest.mark.parametrize("raw,exp", [("12/03/2026", date(2026, 3, 12)), ("12-03-2026", date(2026, 3, 12)), ("05-May-26", date(2026, 5, 5)), ("2026.01.20", date(2026, 1, 20)),
                                     ("17.02.26", date(2026, 2, 17)), ("09 January 2026", date(2026, 1, 9)), ("03/15/2026", date(2026, 3, 15)),
                                     ("2027-03-12 00:00:00", date(2027, 3, 12)), ("2027-03-12T00:00:00", date(2027, 3, 12)),
                                     (46064, date(2026, 2, 11)), ("passed", None), ("TBC", None), ("", None)])
def test_dates(raw, exp):
    assert N.parse_date(raw) == exp


def test_app_date_format_is_dd_mm_yyyy():
    assert N.is_dd_mm_yyyy("12-03-2026")
    assert not N.is_dd_mm_yyyy("2026-03-12")
    assert not N.is_dd_mm_yyyy("13-22-2026")
    assert N.format_date_dmy("2026-03-12") == "12-03-2026"
    assert N.date_format_notice("12-03-2026") == ""
    assert "displays it as DD-MM-YYYY" in N.date_format_notice("2026-03-12")
    assert "invalid or unreadable" in N.date_format_notice("13-22-2026")


def test_review_dates_reject_non_dd_mm_yyyy_input():
    from fastapi import HTTPException
    from app.main import _review_date

    with pytest.raises(HTTPException, match="DD-MM-YYYY"):
        _review_date("2026-03-12", "examination")
    assert _review_date("12-03-2026", "examination")[1] == "2026-03-12"


def test_parser_tracks_excel_date_cell_formats():
    import io
    import openpyxl
    from datetime import datetime
    from app.parser import parse_workbook

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Item", "Serial", "Inspected On", "Next Due"])
    sheet.append(["Chain block", "CB-1", datetime(2026, 3, 12), datetime(2027, 3, 12)])
    sheet["C2"].number_format = "dd-mm-yyyy"
    sheet["D2"].number_format = "mm/dd/yyyy"
    data = io.BytesIO()
    workbook.save(data)

    row = parse_workbook(data.getvalue())[0]["rows"][0]
    assert row["date_formats"] == {"Inspected On": "dd-mm-yyyy", "Next Due": "mm/dd/yyyy"}


def test_excel_timestamp_due_is_parsed_and_preserved():
    from app.llm import LLM
    from app.pipeline import build_rows

    sheets = [{"sheet": "Dubai", "title": "Dubai", "rows": [{"row_no": 2, "cells": {
        "Description": "Chain block 2T", "Serial": "CB-TEST-1",
        "Last exam": "2026-03-12 00:00:00", "Next due": "2027-03-12 00:00:00"}}]}]
    mappings = {"Dubai": [
        {"source": "Description", "target": "description"},
        {"source": "Serial", "target": "serial_no"},
        {"source": "Last exam", "target": "last_exam_date"},
        {"source": "Next due", "target": "register_next_due"},
    ]}
    row = build_rows(sheets, mappings, LLM("heuristic"), None)[0]
    assert row["register_next_due"] == "2027-03-12"
    assert row["register_next_due_raw"] == "2027-03-12 00:00:00"
    assert row["last_exam_date_format_notice"]
    assert row["register_next_due_format_notice"]
    row_with_native_format = build_rows(
        [{**sheets[0], "rows": [{**sheets[0]["rows"][0], "date_formats": {
            "Last exam": "dd-mm-yyyy", "Next due": "dd-mm-yyyy"}}]}],
        mappings, LLM("heuristic"), None,
    )[0]
    assert not row_with_native_format["last_exam_date_format_notice"]
    assert not row_with_native_format["register_next_due_format_notice"]


def test_ambiguous_flag():
    f = []; N.parse_date("02/04/2026", f); assert "AMBIGUOUS_DATE" in f


def test_swl_interval_jurisdiction():
    assert N.parse_swl_kg("1.5 ton") == 1500 and N.parse_swl_kg("1600 KGS") == 1600 and N.parse_swl_kg("2 T") == 2000
    assert N.parse_months("1 year") == 12 and N.parse_months("6M") == 6
    assert N.detect_jurisdiction("JAFZA South, Jebel Ali") == "dubai" and N.detect_jurisdiction("Mussafah ICAD") == "abu_dhabi"


def test_equipment_is_llm_classified_and_spreadsheet_category_is_checked():
    from app.pipeline import build_rows
    from app.mapper import heuristic_map

    class FakeLLM:
        enabled = True

        def json(self, system, user):
            return {"results": [{"id": 0, "category": "MANUAL_APPLIANCE",
                                 "confidence": 0.95, "reason": "chain block"}]}

    cells = {"Description": "Chain block 2T", "Serial": "CB-CATEGORY-1",
             "Last exam": "12-03-2026", "Site": "Dubai"}
    sheets = [{"sheet": "Dubai", "title": "Dubai", "rows": [{"row_no": 2, "cells": cells}]}]
    mappings = {"Dubai": [
        {"source": "Description", "target": "description"},
        {"source": "Serial", "target": "serial_no"},
        {"source": "Last exam", "target": "last_exam_date"},
        {"source": "Site", "target": "site"},
    ]}

    inferred = build_rows(sheets, mappings, FakeLLM(), None)[0]
    assert inferred["category"] == "MANUAL_APPLIANCE"
    assert inferred["category_method"] == "llm"
    assert inferred["category_mismatch"] is None

    with_category = {**mappings, "Dubai": [
        *mappings["Dubai"], {"source": "Register category", "target": "category"}
    ]}
    cells["Register category"] = "Manual lifting equipment"
    matched = build_rows(sheets, with_category, FakeLLM(), None)[0]
    assert matched["category_mismatch"] is None

    cells["Register category"] = "Powered appliance"
    checked = build_rows(sheets, with_category, FakeLLM(), None)[0]
    assert checked["category"] == "MANUAL_APPLIANCE"
    assert "differs from the KTrack category" in checked["category_mismatch"]
    assert heuristic_map(["Equipment Category"])[0]["target"] == "category"


def test_end_to_end_nothing_saved_until_confirm():
    c = TestClient(app); c.post("/api/reset")
    up = c.post("/api/upload", data={"sample": "register_dubai_desert_marine.xlsx"}).json()
    maps = {s["sheet"]: s["mapping"] for s in up["sheets"]}
    rows = c.post(f"/api/batches/{up['batch_id']}/process", json={"mappings": maps}).json()["rows"]
    assert c.get("/api/records").json() == []                      # staged only
    st = {r["status"] for r in rows}
    assert {"new", "duplicate", "error", "rule_conflict"} <= st
    sling = next(r for r in rows if r["serial_no"] == "WS-502")    # register says 12m, EIAC rule says 6m
    assert sling["status"] == "rule_conflict" and sling["next_due"] == "2026-12-10" and sling["rule_id"] == "DXB-ACCESSORY-6M"
    assert sling["rule_source"] and sling["rule_url"] and sling["interval_months"] == 6
    assert [source["tag"] for source in sling["rule_sources"]] == ["S4", "S3", "S7"]
    err = next(r for r in rows if r["status"] == "error")
    res = c.post(f"/api/batches/{up['batch_id']}/confirm", json={"row_ids": [err["id"], sling["id"]]}).json()
    assert res["saved"] == 1 and len(c.get("/api/records").json()) == 1   # unreviewed error rows can't be confirmed
    confirmed_sling = next(r for r in res["rows"] if r["id"] == sling["id"])
    assert confirmed_sling["status"] == "update" and confirmed_sling["conflicts"]
    saved = c.get("/api/records").json()[0]
    assert saved["rule_id"] == sling["rule_id"] and saved["rule_source"] == sling["rule_source"]
    assert saved["rule_sources"] == sling["rule_sources"]
    # re-upload: confirmed row is now a duplicate
    up2 = c.post("/api/upload", data={"sample": "register_dubai_desert_marine.xlsx"}).json()
    rows2 = c.post(f"/api/batches/{up2['batch_id']}/process", json={"mappings": {s["sheet"]: s["mapping"] for s in up2["sheets"]}}).json()["rows"]
    assert next(r for r in rows2 if r["serial_no"] == "WS-502")["status"] == "duplicate"


def test_only_first_duplicate_can_be_saved_but_saved_record_can_be_updated():
    from app import db
    from app.llm import LLM
    from app.pipeline import build_rows

    c = TestClient(app)
    c.post("/api/reset")
    sheets = [{"sheet": "Dubai", "title": "Dubai", "rows": [
        {"row_no": 2, "cells": {"Description": "Chain block 2T", "Serial": "CB-DUP-1",
                                "Last exam": "12-03-2026", "Site": "Dubai", "Tag": "First"}},
        {"row_no": 3, "cells": {"Description": "Chain block 2T", "Serial": "CB-DUP-1",
                                "Last exam": "12-03-2026", "Site": "Dubai", "Tag": "Second"}},
    ]}]
    mappings = {"Dubai": [
        {"source": "Description", "target": "description"},
        {"source": "Serial", "target": "serial_no"},
        {"source": "Last exam", "target": "last_exam_date"},
        {"source": "Site", "target": "site"},
        {"source": "Tag", "target": "tag"},
    ]}
    rows = build_rows(sheets, mappings, LLM("heuristic"), None)
    batch = db.new_batch("duplicates.xlsx", None, sheets, mappings)
    db.save_staging(batch, rows)
    rows = c.get(f"/api/batches/{batch}/rows").json()["rows"]
    first, duplicate = rows
    assert first["status"] == "new"
    assert duplicate["status"] == "duplicate"
    assert duplicate["duplicate_reason"] == "This item already appears earlier in the spreadsheet."

    confirmed = c.post(f"/api/batches/{batch}/confirm", json={"row_ids": [first["id"], duplicate["id"]]}).json()
    assert confirmed["saved"] == 1 and confirmed["skipped"] == 1
    first = next(row for row in confirmed["rows"] if row["id"] == first["id"])
    assert first["status"] == "update" and first["reviewed"] is True
    saved = c.get("/api/records").json()
    assert len(saved) == 1 and saved[0]["tag"] == "First"
    record_id = saved[0]["id"]

    response = c.post(f"/api/batches/{batch}/rows/{first['id']}/override", json={"tag": "Latest first"})
    assert response.status_code == 200
    first = response.json()["rows"][0]
    assert first["status"] == "update"
    confirmed = c.post(f"/api/batches/{batch}/confirm", json={"row_ids": [first["id"]]}).json()
    assert confirmed["saved"] == 1
    assert confirmed["rows"][0]["status"] == "update"
    saved = c.get("/api/records").json()
    assert len(saved) == 1 and saved[0]["id"] == record_id
    assert saved[0]["tag"] == "Latest first"

    response = c.post(f"/api/batches/{batch}/rows/{duplicate['id']}/override", json={"tag": "Edited duplicate"})
    assert response.status_code == 200
    duplicate = response.json()["rows"][1]
    assert duplicate["status"] == "duplicate" and duplicate["reviewed"] is True
    confirmed = c.post(f"/api/batches/{batch}/confirm", json={"row_ids": [duplicate["id"]]}).json()
    assert confirmed["saved"] == 0 and confirmed["skipped"] == 1
    assert c.get("/api/records").json()[0]["tag"] == "Latest first"


def test_reviewed_error_must_be_fixed_before_confirming():
    from app import db
    from app.llm import LLM
    from app.pipeline import build_rows

    c = TestClient(app)
    c.post("/api/reset")
    sheets = [{"sheet": "Dubai", "title": "Dubai", "rows": [{"row_no": 2, "cells": {
        "Description": "Chain block 2T", "Serial": "CB-ERROR-1",
        "Last exam": "2099-01-01", "Site": "Dubai Workshop"}}]}]
    mappings = {"Dubai": [
        {"source": "Description", "target": "description"},
        {"source": "Serial", "target": "serial_no"},
        {"source": "Last exam", "target": "last_exam_date"},
        {"source": "Site", "target": "site"},
    ]}
    rows = build_rows(sheets, mappings, LLM("heuristic"), None)
    batch = db.new_batch("review.xlsx", None, sheets, mappings)
    db.save_staging(batch, rows)
    row_id = db.load_staging(batch)[0]["id"]
    assert c.get(f"/api/batches/{batch}/rows").json()["rows"][0]["status"] == "error"

    response = c.post(f"/api/batches/{batch}/rows/{row_id}/override", json={"tag": "Reviewed error"})
    assert response.status_code == 200
    row = response.json()["rows"][0]
    assert row["status"] == "error" and row["reviewed"] is True
    confirmed = c.post(f"/api/batches/{batch}/confirm", json={"row_ids": [row_id]}).json()
    assert confirmed["saved"] == 0 and confirmed["skipped"] == 1
    assert c.get("/api/records").json() == []
    response = c.post(f"/api/batches/{batch}/rows/{row_id}/override", json={"last_exam_date": "01-01-2026"})
    assert response.status_code == 200 and response.json()["rows"][0]["status"] == "new"
    confirmed = c.post(f"/api/batches/{batch}/confirm", json={"row_ids": [row_id]}).json()
    assert confirmed["saved"] == 1 and c.get("/api/records").json()[0]["tag"] == "Reviewed error"


def test_override_recomputes_due_date():
    c = TestClient(app); c.post("/api/reset")
    up = c.post("/api/upload", data={"sample": "register_rak_gulfstone.xlsx"}).json()
    maps = {s["sheet"]: s["mapping"] for s in up["sheets"]}
    rows = c.post(f"/api/batches/{up['batch_id']}/process", json={"mappings": maps}).json()["rows"]
    h = next(r for r in rows if r["serial_no"] == "GS-W010")
    assert h["category"] == "REVIEW" and h["status"] == "error" and h["next_due"] is None
    response = c.post(f"/api/batches/{up['batch_id']}/rows/{h['id']}/override", json={
        "category": "POWERED_APPLIANCE", "next_exam_date": "01-10-2027"})
    assert response.status_code == 200
    rows = response.json()["rows"]
    h = next(r for r in rows if r["serial_no"] == "GS-W010")
    assert h["status"] == "new" and h["next_due"] == "2027-10-01" and h["rule_id"] == "RAK-POWERED_APPLIANCE-12M"
    rows = c.post(f"/api/batches/{up['batch_id']}/rows/{h['id']}/override",
                  json={"last_exam_date": "10-09-2026"}).json()["rows"]
    h = next(r for r in rows if r["serial_no"] == "GS-W010")
    assert h["next_due"] == "2027-10-01"
    mix = next(r for r in rows if r["serial_no"] == "GS-M013")      # Mussafah row inside a RAK file
    assert mix["jurisdiction"] == "abu_dhabi"


def test_reviewer_can_fix_missing_serial_and_edit_fields():
    from app import db
    from app.llm import LLM
    from app.pipeline import build_rows

    c = TestClient(app)
    c.post("/api/reset")
    sheets = [{"sheet": "Dubai", "title": "Dubai", "rows": [{"row_no": 2, "cells": {
        "Description": "Wire rope sling", "Serial": "", "Last exam": "2026-03-03",
        "Next due": "2026-09-03"}}]}]
    mappings = {"Dubai": [
        {"source": "Description", "target": "description"},
        {"source": "Serial", "target": "serial_no"},
        {"source": "Last exam", "target": "last_exam_date"},
        {"source": "Next due", "target": "register_next_due"},
    ]}
    rows = build_rows(sheets, mappings, LLM("heuristic"), None)
    batch = db.new_batch("review.xlsx", None, sheets, mappings)
    db.save_staging(batch, rows)
    row_id = db.load_staging(batch)[0]["id"]

    response = c.post(f"/api/batches/{batch}/rows/{row_id}/override", json={
        "serial_no": "wr-001", "description": "Chain block 2T review", "swl_raw": "2T",
        "tag": "TAG-001", "site": "Jebel Ali terminal", "cert_no": "CERT-001",
        "last_exam_date": "03-03-2026", "register_interval": "12 months",
    })
    assert response.status_code == 200
    fixed = response.json()["rows"][0]
    assert response.json()["changed"] is True
    assert fixed["serial_no"] == "WR-001" and fixed["description"] == "Chain block 2T review"
    assert fixed["tag"] == "TAG-001" and fixed["cert_no"] == "CERT-001"
    assert fixed["category"] == "MANUAL_APPLIANCE"
    assert fixed["swl_kg"] == 2000 and fixed["register_interval"] == 12
    assert fixed["interval_months"] == 6
    assert fixed["next_due"] == "2026-09-03" and fixed["status"] == "rule_conflict"
    no_op = c.post(f"/api/batches/{batch}/rows/{row_id}/override", json={
        "serial_no": "WR-001", "description": "Chain block 2T review", "swl_raw": "2T",
        "tag": "TAG-001", "site": "Jebel Ali terminal", "cert_no": "CERT-001",
        "last_exam_date": "03-03-2026", "register_interval": "12 months",
    })
    assert no_op.json()["changed"] is False
    assert c.post(f"/api/batches/{batch}/confirm", json={"row_ids": [row_id]}).json()["saved"] == 1
    exported = c.get("/api/records.csv").text.splitlines()
    assert exported[0] == "Category,Tag,Item,Serial,Capacity,Site,Inspected On,Rule Interval (months),Spreadsheet Interval,Cert No.,Next Exam Date"
    assert "MANUAL_APPLIANCE,TAG-001,Chain block 2T review,WR-001,2T,Jebel Ali terminal,2026-03-03,6,12 months,CERT-001,2026-09-03" in exported


def test_missing_required_columns_are_filled_automatically():
    from app.mapper import map_columns, missing_required
    from app.llm import LLM
    cells = [{"Col A": f"Chain block {i}T", "Col B": f"CB{i}00{i}", "Col C": f"{10+i}/03/2026", "Col D": "x"} for i in range(1, 7)]
    out = map_columns(["Col A", "Col B", "Col C", "Col D"], cells, LLM("heuristic"))   # headers say nothing
    assert missing_required(out) == []
    assert {m["source"]: m["target"] for m in out}["Col C"] == "last_exam_date"
    assert {m["source"]: m["target"] for m in out}["Col B"] == "serial_no"


def test_llm_fill_used_when_enabled(monkeypatch):
    from app import mapper
    class Fake:
        enabled = True
        def json(self, system, user):
            if "still unmapped" in user.lower():
                return {"mappings": [{"source": "Col C", "target": "last_exam_date", "confidence": 0.8, "reason": "dates"}]}
            return {"mappings": []}
    cells = [{"Item": "Sling", "Serial": "S1", "Col C": "10/03/2026"}]
    out = mapper.map_columns(["Item", "Serial", "Col C"], cells, Fake())
    assert next(m for m in out if m["source"] == "Col C")["method"] == "llm" and mapper.missing_required(out) == []


def test_records_csv_is_downloadable():
    c = TestClient(app)
    c.post("/api/reset")
    response = c.get("/api/records.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert 'attachment; filename="ktrack-records.csv"' == response.headers["content-disposition"]
    assert response.text.startswith("Category,Tag,Item,Serial,Capacity,Site,Inspected On,Rule Interval (months),Spreadsheet Interval,Cert No.,Next Exam Date")


def test_confirmed_record_can_be_deleted():
    from app import db

    c = TestClient(app)
    c.post("/api/reset")
    batch = db.new_batch("review.xlsx", None, [], {})
    db.commit([{"serial_no": "CB-DELETE-1", "jurisdiction": "dubai",
                "last_exam_date": "2026-01-01", "description": "Chain block"}], batch)

    saved = c.get("/api/records").json()
    assert len(saved) == 1
    response = c.delete(f"/api/records/{saved[0]['id']}")

    assert response.status_code == 200
    assert c.get("/api/records").json() == []
    assert c.delete(f"/api/records/{saved[0]['id']}").status_code == 404


def test_existing_records_receive_current_rule_sources():
    from app import db

    c = TestClient(app)
    c.post("/api/reset")
    batch = db.new_batch("review.xlsx", None, [], {})
    db.commit([{"serial_no": "SL-OLD-1", "jurisdiction": "dubai", "category": "ACCESSORY",
                "last_exam_date": "2026-01-01", "rule_id": "DXB-ACCESSORY-6M",
                "rule_source": "Old source text", "rule_url": "https://example.com"}], batch)

    saved = c.get("/api/records").json()[0]

    assert [source["tag"] for source in saved["rule_sources"]] == ["S4", "S3", "S7"]


def test_deleting_batch_removes_staging_but_preserves_confirmed_records():
    from app import db

    c = TestClient(app)
    c.post("/api/reset")
    sheets = [{"sheet": "Dubai", "title": "Dubai", "rows": []}]
    batch = db.new_batch("review.xlsx", None, sheets, {})
    db.save_staging(batch, [{"id": 1, "serial_no": "CB-1"}])
    db.commit([{"serial_no": "CB-1", "jurisdiction": "dubai", "last_exam_date": "2026-01-01"}], batch)

    response = c.delete(f"/api/batches/{batch}")

    assert response.status_code == 200
    assert db.get_batch(batch) is None
    assert db.load_staging(batch) == []
    assert len(c.get("/api/records").json()) == 1


def test_llm_reports_cloudflare_1010(monkeypatch, tmp_path):
    import io
    from urllib.error import HTTPError
    from app.llm import LLM

    def blocked(request, timeout):
        raise HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(b"error code: 1010"))

    monkeypatch.setattr("urllib.request.urlopen", blocked)
    client = LLM("groq", cache_path=tmp_path / "cache.json")
    with pytest.raises(RuntimeError, match="Cloudflare error 1010"):
        client._post("https://api.groq.com/openai/v1/chat/completions", {})
