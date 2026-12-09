.PHONY: run local eval test data
run:            ## one command: docker compose up --build  -> http://localhost:8000
	docker compose up --build
local:          ## no Docker: venv + uvicorn  -> http://localhost:8000
	python -m venv .venv && . .venv/bin/activate && pip install -q -r requirements.txt && \
	  set -a && [ -f .env ] && . ./.env; set +a; PYTHONPATH=backend uvicorn app.main:app --port 8000
eval:           ## accuracy report (works offline: uses keyword baseline or cached LLM answers)
	python eval/run.py --offline
test:
	pip install -q -r requirements-dev.txt && PYTHONPATH=backend pytest -q backend/tests
data:
	python data/generate_data.py
