# syntax=docker/dockerfile:1
# API + Celery worker/beat image. Based on the official Playwright image so Chromium
# and its system libraries are present for browser-automation nodes.
FROM mcr.microsoft.com/playwright/python:v1.49.1-noble
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgl1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
# Optional build secret 'extra_ca' lets builds behind a TLS-inspecting corporate proxy trust its CA.
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -f /run/secrets/extra_ca ]; then export PIP_CERT=/run/secrets/extra_ca; fi; \
    pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m -u 10001 novarq && mkdir -p /app/data/files && chown -R novarq /app/data
USER novarq
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
