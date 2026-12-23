# syntax=docker/dockerfile:1
# Build context is the repository root:  docker build -f api/Dockerfile -t merchantmatch .

# ---- stage 1: dashboard --------------------------------------------------------------
FROM node:20-alpine AS dashboard
WORKDIR /dashboard
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY dashboard/ ./
RUN npm run build

# ---- stage 2: api ---------------------------------------------------------------------
FROM python:3.11-slim AS api
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBUG=false
WORKDIR /app
COPY api/pyproject.toml ./
# Install deps first so source edits do not bust the layer.
RUN mkdir -p config core merchants enrichment && touch config/__init__.py core/__init__.py \
    merchants/__init__.py enrichment/__init__.py && pip install .
COPY api/ ./
RUN pip install --no-deps .
COPY --from=dashboard /dashboard/dist ./dashboard_dist

# Run as an unprivileged user; the image needs no write access to /app at runtime.
RUN useradd --system --no-create-home --uid 10001 app && chown -R app:app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/')" || exit 1
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-"]
