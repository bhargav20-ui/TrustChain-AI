FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TRUSTCHAIN_DB_PATH=/app/data/trustchain.db

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 trustchain
COPY . .
RUN mkdir -p /app/data && chown trustchain:trustchain /app/data
USER trustchain
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=8s --start-period=20s --retries=3 \
  CMD ["python", "scripts/healthcheck.py", "--http"]
CMD ["sh", "-c", "python scripts/healthcheck.py --init && exec streamlit run app.py --server.address=0.0.0.0 --server.port=8501"]
