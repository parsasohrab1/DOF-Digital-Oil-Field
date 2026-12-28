FROM python:3.11-slim

WORKDIR /app

COPY shared/requirements.txt ./shared/requirements.txt
COPY data-ingestion-service/requirements.txt ./data-ingestion-service/requirements.txt

RUN pip install --no-cache-dir -r shared/requirements.txt -r data-ingestion-service/requirements.txt

COPY shared/ ./shared/
COPY data-ingestion-service/ ./data-ingestion-service/

WORKDIR /app/data-ingestion-service

EXPOSE 8002

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8002"]
