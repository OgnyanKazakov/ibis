# Spec-to-Backlog: one image that serves the UI and the API on port 8000.
# vLLM and Jira are external. Configuration comes from the environment (.env).

# --- Stage 1: build the UI -----------------------------------------------------------
FROM node:24-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# `npm run build` also type-checks the tests, which import backend fixtures that are not in
# this image; the bundle itself only needs Vite. Types are checked with `npm run check`.
RUN npx vite build

# --- Stage 2: the service ----------------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY backend/pyproject.toml /src/backend/pyproject.toml
COPY backend/src /src/backend/src
RUN pip install /src/backend && rm -rf /src

# Seed content for version 1 of the Settings documents, and the attribution notice.
COPY prompts/ /app/prompts/
COPY rules/ /app/rules/
COPY NOTICE /app/NOTICE
COPY --from=ui /ui/dist /app/frontend-dist

RUN useradd --uid 10001 --no-create-home --home-dir /app app && mkdir -p /data && chown app:app /data
USER app

ENV FRONTEND_DIST_DIR=/app/frontend-dist \
    SEED_CONTENT_DIR=/app \
    DATABASE_PATH=/data/spec2backlog.db
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "spec2backlog.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
