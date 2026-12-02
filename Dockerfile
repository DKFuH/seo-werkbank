# syntax=docker/dockerfile:1
# ---- build the frontend -------------------------------------------------------------------
FROM node:20-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- runtime ------------------------------------------------------------------------------
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    SEO_DATA_DIR=/data SEO_FRONTEND_DIST=/app/frontend/dist
WORKDIR /app/backend
ARG PIP_EXTRAS=""
COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install ".${PIP_EXTRAS}"
COPY backend/alembic ./alembic
COPY backend/alembic.ini ./
COPY --from=frontend /build/dist /app/frontend/dist
RUN useradd --create-home --uid 1000 seo && mkdir -p /data && chown -R seo:seo /data /app
ARG SEO_INSTALL_RENDER=false
ARG PLAYWRIGHT_VERSION=1.65.2
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright-browsers
RUN if [ "$SEO_INSTALL_RENDER" = "true" ]; then \
      apt-get update && \
      apt-get install -y --no-install-recommends libatomic1 && \
      pip install "playwright==${PLAYWRIGHT_VERSION}" && \
      python -m playwright install --with-deps chromium && \
      chmod -R a+rX /opt/playwright-browsers && \
      rm -rf /var/lib/apt/lists/*; \
    elif [ "$SEO_INSTALL_RENDER" != "false" ]; then \
      echo "SEO_INSTALL_RENDER must be true or false" >&2; exit 1; \
    fi

USER seo
ARG SEO_BUILD_REVISION=unknown
LABEL org.opencontainers.image.revision=$SEO_BUILD_REVISION
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"
# One worker on purpose: background jobs and the scheduler live in this process (see ARCHITECTURE_DECISIONS.md, ADR-003).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
