"""Read messy workbooks: find the header row, fill merged cells, drop junk rows. No LLM."""
import io
from datetime import date, datetime
import openpyxl
from .normalise import clean_text


def _fill_merged(ws):
    for rng in list(ws.merged_cells.ranges):
        val = ws.cell(rng.min_row, rng.min_col).value
        ws.unmerge_cells(str(rng))
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                ws.cell(r, c).value = val


def _is_header(row) -> bool:
    texts = {c.strip() for c in row if isinstance(c, str) and c.strip()}  # distinct: a merged title is not a header
    return len(texts) >= 3 and len(texts) >= 0.6 * len([c for c in row if c not in (None, "")])


def parse_workbook(data: bytes) -> list[dict]:
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    sheets = []
    for ws in wb.worksheets:
        _fill_merged(ws)
        rows = list(ws.iter_rows(values_only=True))
        h = next((i for i, r in enumerate(rows[:30]) if _is_header(r)), None)
        if h is None:
            continue
        title = " | ".join(clean_text(c) for r in rows[:h] for c in r if clean_text(c))
        title = f"{ws.title} | {title}" if title else ws.title
        headers = []
        for j, c in enumerate(rows[h]):
            name = clean_text(c) or f"(col {j+1})"
            headers.append(name if name not in headers else f"{name} ({j+1})")
        out = []
        for i, r in enumerate(rows[h + 1:], start=h + 2):
            vals = list(r) + [None] * (len(headers) - len(r))
            if all(clean_text(v) == "" for v in vals):
                continue
            first = clean_text(vals[0]).lower()
            if first.startswith(("total", "grand total", "note", "prepared", "signed")) and sum(1 for v in vals if clean_text(v)) <= 2:
                continue
            cells = dict(zip(headers, vals[:len(headers)]))
            date_formats = {
                headers[j]: ws.cell(i, j + 1).number_format
                for j, value in enumerate(vals[:len(headers)])
                if isinstance(value, (date, datetime)) or ws.cell(i, j + 1).is_date
            }
            out.append({"row_no": i, "cells": cells, "date_formats": date_formats})
        sheets.append({"sheet": ws.title, "title": title, "headers": headers, "rows": out})
    return sheets
