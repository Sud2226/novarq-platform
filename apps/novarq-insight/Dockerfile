# ---- build the web app
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Empty for a standalone install. The NOVARQ platform builds with /insight/, /insight and /login.
ARG VITE_BASE_PATH=/
ARG VITE_API_URL=
ARG VITE_PLATFORM_LOGIN=
ENV VITE_BASE_PATH=$VITE_BASE_PATH VITE_API_URL=$VITE_API_URL VITE_PLATFORM_LOGIN=$VITE_PLATFORM_LOGIN
RUN npm run build

# ---- API + static frontend in one lean image
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    NOVARQ_STORAGE_DIR=/data/storage
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY sample_data/ /sample_data/
COPY --from=web /web/dist ./static
RUN useradd -r -u 10001 novarq && mkdir -p /data/storage && chown -R novarq /data /app
USER novarq
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/api/health')"
CMD ["sh", "-c", "alembic upgrade head && if [ \"$NOVARQ_SEED_DEMO\" = \"true\" ]; then python -m app.seed --samples /sample_data; fi && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
