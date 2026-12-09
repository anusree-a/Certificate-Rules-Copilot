FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY data ./data
COPY eval ./eval
ENV PYTHONPATH=/app/backend DB_PATH=/app/storage/app.db LLM_CACHE_PATH=/app/storage/llm_cache.json SAMPLES_DIR=/app/data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
