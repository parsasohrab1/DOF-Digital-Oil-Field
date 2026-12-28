FROM python:3.11-slim

WORKDIR /app

COPY shared/requirements.txt ./shared/requirements.txt
COPY auth-service/requirements.txt ./auth-service/requirements.txt

RUN pip install --no-cache-dir -r shared/requirements.txt -r auth-service/requirements.txt

COPY shared/ ./shared/
COPY auth-service/ ./auth-service/

WORKDIR /app/auth-service

EXPOSE 8001

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]