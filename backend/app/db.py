"""SQLite via stdlib. Tables: batches, staging (unconfirmed), records (confirmed)."""
import json, os, sqlite3, uuid
from datetime import datetime
from pathlib import Path

DB_PATH = Path(os.getenv("DB_PATH", "storage/app.db"))


def conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS batches(id TEXT PRIMARY KEY, filename TEXT, created_at TEXT, default_jur TEXT, sheets TEXT, mappings TEXT);
    CREATE TABLE IF NOT EXISTS staging(id INTEGER PRIMARY KEY AUTOINCREMENT, batch_id TEXT, data TEXT);
    CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY AUTOINCREMENT, serial_no TEXT, jurisdiction TEXT, last_exam_date TEXT,
        data TEXT, confirmed_at TEXT, batch_id TEXT, UNIQUE(serial_no, jurisdiction));
    """)
    return c


def new_batch(filename, default_jur, sheets, mappings) -> str:
    bid = uuid.uuid4().hex[:10]
    with conn() as c:
        c.execute("INSERT INTO batches VALUES(?,?,?,?,?,?)",
                  (bid, filename, datetime.now().isoformat(timespec="seconds"), default_jur,
                   json.dumps(sheets, default=str), json.dumps(mappings)))
    return bid


def get_batch(bid) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM batches WHERE id=?", (bid,)).fetchone()
    return None if not r else {**dict(r), "sheets": json.loads(r["sheets"]), "mappings": json.loads(r["mappings"])}


def save_staging(bid, rows):
    with conn() as c:
        c.execute("DELETE FROM staging WHERE batch_id=?", (bid,))
        c.executemany("INSERT INTO staging(batch_id,data) VALUES(?,?)", [(bid, json.dumps(r)) for r in rows])


def update_staging(rows_with_ids):
    with conn() as c:
        c.executemany("UPDATE staging SET data=? WHERE id=?", [(json.dumps(r), r["id"]) for r in rows_with_ids])


def load_staging(bid) -> list[dict]:
    with conn() as c:
        return [{**json.loads(r["data"]), "id": r["id"]} for r in c.execute("SELECT * FROM staging WHERE batch_id=? ORDER BY id", (bid,))]


def existing_index() -> dict:
    with conn() as c:
        return {
            (r["serial_no"], r["jurisdiction"]): {"id": r["id"], "last_exam_date": r["last_exam_date"]}
            for r in c.execute("SELECT * FROM records")
        }


def commit(rows: list[dict], bid: str) -> int:
    now = datetime.now().isoformat(timespec="seconds")
    with conn() as c:
        for r in rows:
            record_data = {k: v for k, v in r.items() if k not in ("reviewed", "confirmed_record_id")}
            values = (r["serial_no"], r["jurisdiction"], r["last_exam_date"], json.dumps(record_data), now, bid)
            record_id = r.get("confirmed_record_id")
            if record_id:
                updated = c.execute("""UPDATE records SET serial_no=?,jurisdiction=?,last_exam_date=?,data=?,confirmed_at=?,batch_id=?
                    WHERE id=?""", (*values, record_id))
                if not updated.rowcount:
                    record_id = None
            if not record_id:
                c.execute("""INSERT INTO records(serial_no,jurisdiction,last_exam_date,data,confirmed_at,batch_id) VALUES(?,?,?,?,?,?)
                    ON CONFLICT(serial_no,jurisdiction) DO UPDATE SET last_exam_date=excluded.last_exam_date,data=excluded.data,
                    confirmed_at=excluded.confirmed_at,batch_id=excluded.batch_id""", values)
                record_id = c.execute(
                    "SELECT id FROM records WHERE serial_no=? AND jurisdiction=?",
                    (r["serial_no"], r["jurisdiction"]),
                ).fetchone()["id"]
            r["confirmed_record_id"] = record_id
    return len(rows)


def list_records() -> list[dict]:
    with conn() as c:
        return [{**json.loads(r["data"]), "id": r["id"], "confirmed_at": r["confirmed_at"]}
                for r in c.execute("SELECT * FROM records ORDER BY id")]


def delete_record(record_id: int) -> bool:
    with conn() as c:
        result = c.execute("DELETE FROM records WHERE id=?", (record_id,))
        return result.rowcount > 0


def reset():
    with conn() as c:
        c.executescript("DELETE FROM records; DELETE FROM staging; DELETE FROM batches;")


def delete_batch(bid):
    with conn() as c:
        c.execute("DELETE FROM staging WHERE batch_id=?", (bid,))
        c.execute("DELETE FROM batches WHERE id=?", (bid,))
