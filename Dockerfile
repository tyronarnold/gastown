# FinAlly - single-container build (see planning/PLAN.md §11).
#
#   docker build -t finally .
#   docker run -v finally-data:/app/db -p 8000:8000 --env-file .env finally
#
# Prefer scripts/start_mac.sh or scripts/start_windows.ps1, which wrap the above.

# ---------------------------------------------------------------------------
# Stage 1: build the Next.js static export (frontend/out/)
# ---------------------------------------------------------------------------
# PLAN.md §11 names Node 20; the frontend toolchain (Next 16, vitest 5, vite 8)
# requires Node >= 22.12, so the build stage uses Node 22.
FROM node:22-slim AS frontend

ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /frontend

# Install dependencies first so this layer is cached until the lockfile changes.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

# ---------------------------------------------------------------------------
# Stage 2: Python runtime serving the API and the static frontend
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

# uv, pinned to the minor version the lockfile was produced with.
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /bin/

# LITELLM_LOCAL_MODEL_COST_MAP: use litellm's bundled model cost map instead of
# fetching it from the network on import (faster, offline-safe startup).
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    LITELLM_LOCAL_MODEL_COST_MAP=True \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Production dependencies only, exactly as locked. Copying the manifest and
# lockfile on their own keeps this layer cached across source-only changes.
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/ ./
RUN uv sync --frozen --no-dev

# Static export, served by FastAPI at "/" (mounted after the API routers).
COPY --from=frontend /frontend/out/ ./static/

# The SQLite database lives on the finally-data volume mounted here.
ENV DB_PATH=/app/db/finally.db
RUN mkdir -p /app/db
VOLUME ["/app/db"]

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
