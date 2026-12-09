# KTrack Certificate Rules Copilot (Task A)

Imports messy lifting-equipment Excel registers, lets an LLM **map columns and classify items**, then **code** (not the LLM) calculates the next examination date from a rule table. A person reviews and confirms; nothing is saved before that.

## Run it (one command)
```bash
cp .env.example .env        # optional: add a free Gemini/Groq key. Works without one.
docker compose up --build   # then open http://localhost:8000
```
No Docker: `make local` (creates a venv, installs, starts on :8000). Evaluation: `make eval`. Tests: `make test`.

With no key the app uses a **keyword fallback classifier** and a **header-regex mapper** (status shown top-right). To use an LLM, set `LLM_PROVIDER=gemini|groq|ollama` plus the matching key or local Ollama URL in `.env` (all have free options). The checked-in `.env.example` shows the provider/key settings. A provider-side `HTTP 403` / Cloudflare `1010` response means the provider is rejecting access; check the provider account/network or configure another provider.

Demo path: Upload your Excel file → columns are mapped and classified automatically → Review (filter rows, edit fields including the next exam date, and see statuses update) → Confirm selected (or select all confirmable rows) → Records. The review screen counts edited rows. Refreshing the page clears the current unconfirmed batch but preserves confirmed records. Confirmed records can be deleted individually from the Records page and exported as CSV with Tag, Item, Serial, Capacity, Site, Inspected On, Interval, Cert No., and Next Exam Date columns. The header shows whether the AI is connected.

## Architecture
```
Excel ─▶ parser.py (header row, merged cells, junk rows)        [code]
      ─▶ mapper.py (column → field, confidence)                  [LLM, regex fallback, validated]
      ─▶ normalise.py (dates, SWL, serial, jurisdiction)         [code]
      ─▶ classifier.py (category, confidence, reason)            [LLM batched+cached, keyword fallback]
      ─▶ rules.py + rules.yaml (interval, next due, source)      [code only]
      ─▶ reconcile.py (new/update/duplicate/error/rule_conflict) [code]
      ─▶ staging table ─▶ human Confirm ─▶ records table (SQLite)
```
Layout: `backend/app` (FastAPI + single-page UI in `static/`), `data/` (registers + `generate_data.py`), `eval/` (labelled set, `run.py`, `report.md`), `docs/`.

## Design decisions
- **LLM interprets, code decides, human confirms.** The LLM never outputs a date or interval. It only returns an enum category + confidence + reason, validated against the allowed list; anything invalid falls back to keywords.
- **Rules are data** (`rules.yaml`: category × jurisdiction → months, rule id, source clause, link, confidence, note). Every record carries `rule_id` and source. Intervals in the spreadsheet are only *compared*, never trusted.
- **Stricter reading wins on source conflicts** (Dubai accessories 6m, pad eyes 6m) and the conflict is stored as a note and shown. Pad eyes are always flagged `rule_conflict`.
- **Statuses** (precedence error > duplicate > rule_conflict > update > new): error = missing serial/date, future date, unknown jurisdiction, or category REVIEW. Duplicate = same serial+jurisdiction+exam date in the file, already saved, or a newer saved exam exists. Update = same serial, newer exam than the saved one.
- **Date ambiguity**: slash dates read as dd/mm (UAE); if both parts ≤12 the row gets an `AMBIGUOUS_DATE` note; clearly mm/dd is accepted with a note.
- **Jurisdiction** is detected per row (emirate column → site → sheet title → upload default), so a RAK client with an Abu Dhabi branch row gets the Abu Dhabi rules.
- **Cost control for free tiers**: descriptions deduplicated and sent ~20 per call, temperature 0, every answer cached on disk by prompt hash, retry with backoff on 429.
- Prompt-injection hygiene: cell text is passed as data, outputs are schema-validated.

## Trade-offs / known limits
- UI is one vanilla-JS HTML file served by FastAPI (no Node build) → true one-command start, less polish than React.
- SQLite, no auth, no multi-user locking.
- Mapping is per sheet; a workbook mixing different layouts across sheets is handled, but merged data blocks beside each other are not.
- Rules marked medium confidence: Dubai manual equipment (Trakhees Annex 1 rows unreadable), RAK mainland (federal ETR 06 applied), variable-radius crane load-test interval only known for Abu Dhabi.
- Pulley/snatch blocks: memo groups them as accessories, EIAC lists pulleys as manual equipment. Classified ACCESSORY with low confidence (0.55) so they are flagged.
- The keyword baseline was written by me after seeing similar descriptions, so its eval score is optimistic. Treat the two deliberate misses (Arabic term, misspelling "Tirfer") as the real signal.
- The Gemini/Groq/Ollama request code follows the public REST formats but **was not run against live APIs in the build environment**. Run once with your key and commit `eval/llm_cache.json` so reviewers can use `--offline`.
- Free-tier model names change: override with `GEMINI_MODEL` / `GROQ_MODEL`.

## Evaluation
`python eval/run.py [--provider gemini] [--offline]` → `eval/report.md`: 42 hand-labelled rows (category, jurisdiction, next due), baseline vs LLM, per-category recall, top failure patterns, every failing row. Labels come from the memo's rules, not from running the code.

## Adding a client in Saudi Arabia
1. Research the Saudi rules (e.g. which authority/standard governs lifting equipment) and add `saudi` under `jurisdictions:` and a `saudi:` entry per category in `rules.yaml`, each with source + link. Engine code is unchanged.
2. Add Saudi place names (Riyadh, Jubail, Dammam, Yanbu, NEOM…) to `_JUR` in `normalise.py`; rename "emirate" to "jurisdiction" in labels.
3. Hijri dates and Eastern Arabic digits (٠١٢٣) in `parse_date` (e.g. `hijri-converter`); extend `PATTERNS` and keyword lists with Saudi/Arabic headers and terms (the LLM already handles most Arabic).
4. Add a Saudi sample register and 10+ labelled eval rows; re-run `make eval`.
5. If rules differ by sector (e.g. Aramco, Royal Commission sites), extend the rule key from `category × jurisdiction` to `category × jurisdiction × site-regime`.

## Before you submit (things I could not do for you)
- Replace each `url` in `rules.yaml` with the exact PDF link of the cited clause and put the same links in the memo.
- Fix the memo (2 pages max, links on every source, remove stray text and the duplicated heading in section 3). `docs/research_memo_DRAFT.pdf` is your original.
- Fill `docs/research_log.md` truthfully (searches, rejected sources, AI errors).
- Re-check the 42 labels yourself, record the demo video, push to Git.
