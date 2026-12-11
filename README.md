# KTrack Certificate Rules Copilot

KTrack imports lifting-equipment inspection registers from Excel. It maps spreadsheet columns, classifies equipment, checks the register's dates against researched examination rules, and lets a reviewer confirm records before they are saved.

## Run the app

You need Docker Desktop installed and running. From the project folder, run this one command ( Add the LLM API before running) :

```powershell
docker compose up --build
```

Then open [http://localhost:8000](http://localhost:8000). The first run builds the app image and may take a few minutes. The app works without an API key: it uses local keyword-based classification and column matching. Stop it with `Ctrl+C`. Confirmed records are kept in the `storage` folder.

###  Enable an LLM

To use Gemini model, create a `.env` file from `.env.example`, select a provider, and add its required key or URL. Restart with `docker compose up --build`. Keep API keys private; do not commit `.env`.

## Using the app

1. Upload an `.xlsx` register.
2. Check the suggested column mapping.
3. Review the rows. KTrack classifies each item from its description. 
4. Confirm the selected rows. Only confirmed records are saved.
5. View, delete, or export confirmed records from **Records**.

Dates are shown and entered as `DD-MM-YYYY`. KTrack parses other spreadsheet date formats when possible and reports dates it cannot read.

## Design decisions

- **AI interprets; code calculates.** An enabled LLM can map columns and classify equipment. Answers are checked against the app's allowed fields and categories. 

- **The spreadsheet is evidence.** KTrack classifies from the equipment description even when the spreadsheet has no category. When a category is present, KTrack compares it with its own classification and flags differences for a reviewer.

- **Intervals come from researched rules.** The rules table uses equipment category and jurisdiction to select an interval and source. Code calculates the next examination date; it does not ask the LLM to calculate it or trust the spreadsheet's interval.

- **A person confirms records.** Review shows new, update, duplicate, error, and rule-conflict rows. Unresolved errors and duplicates cannot be confirmed. Rule conflicts are shown so a reviewer can check them before saving.

- **Keep dates consistent.** Dates are stored internally in ISO format and displayed as `DD-MM-YYYY`.

- **Keep the system simple to run.** The interface is a single HTML page served by FastAPI, and SQLite stores records locally. This avoids a separate frontend build step.

## Trade-offs and limitations

- Mapping is performed per worksheet. Workbooks with complicated merged layouts or multiple tables placed side by side may need manual cleanup.
- SQLite is suitable for a local single-user demo. The app has no authentication or multi-user locking and is not configured as a production service.
- Evaluation labels are hand-written. The keyword baseline was developed using similar examples, so its score may overstate performance on new registers. The LLM should be evaluated on additional client data before operational use.
- If an external LLM provider is enabled, spreadsheet samples and equipment descriptions may be sent to that provider for mapping or classification. Use only data approved for that service.

## Evaluation and tests

Run the evaluation from the project folder:

```powershell
python eval/run.py --offline
```

This checks two hand-labelled sets: 40 rows from a messy Excel register and 42 equipment descriptions. The script refuses datasets with fewer than 30 rows, checks category and due-date accuracy, and writes the detailed results and most common failure patterns to `eval/report.md`. Expected due dates are checked against a separate calculator based on the research memo's intervals, not the app's rule table.

## Adding a client in Saudi Arabia

Do not assume the UAE intervals apply in Saudi Arabia. Research and confirm the applicable Saudi requirements first, including any differences by equipment type, industry, and site operator.

1. **Document the rules.** Identify the relevant Saudi authorities, standards, and site-specific requirements. Record source links, examination intervals, equipment groupings, certificate requirements, disagreements, and unresolved questions.

2. **Add the jurisdiction and rule data.** Add a Saudi jurisdiction entry and the researched intervals, source citations, and links for each supported equipment category in `backend/app/rules.yaml`. Do not add an interval until it has a source and an explicit decision.

3. **Teach KTrack to recognize locations.** Add confirmed Saudi city and region names to the jurisdiction detector in `backend/app/normalise.py`. Update interface labels from “emirate” to “jurisdiction” where appropriate.

4. **Review local data formats and terminology.** Check Saudi register headers, category names, Arabic terms, date conventions, and number formats. Extend the mapper and classifier only where sample data shows they are needed.

5. **Add evidence and test it.** Create a realistic Saudi sample register and hand-label examples for every new rule group. Run the evaluation and tests; verify both category decisions and calculated due dates against the research.
