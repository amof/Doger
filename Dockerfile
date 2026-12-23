# syntax=docker/dockerfile:1

# ---- build: install dependencies and collect static files ----
FROM python:3.15-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project
COPY . .
RUN DOGER_SECRET_KEY=build-only DOGER_DATA_DIR=/tmp/build-data \
    /app/.venv/bin/python manage.py collectstatic --noinput

# ---- runtime ----
FROM python:3.15-slim
# The short git commit, passed by bin/build or CI; empty shows as "dev".
ARG GIT_COMMIT=""
# The git tag built from, if any; the tag v<version> makes a release, which shows just the version.
ARG GIT_TAG=""
ENV PATH="/app/bin:/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DOGER_DATA_DIR=/data \
    DOGER_GIT_COMMIT=$GIT_COMMIT \
    DOGER_GIT_TAG=$GIT_TAG
RUN groupadd --gid 1000 doger \
 && useradd --uid 1000 --gid 1000 --no-create-home --shell /usr/sbin/nologin doger \
 && mkdir /data && chown 1000:1000 /data
WORKDIR /app
COPY --from=build /app /app
USER 1000:1000
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)"]
ENTRYPOINT ["/app/docker-entrypoint.sh"]
# No control socket (gunicornc): Doger does not use it, and gunicorn would put it in a home folder the
# container's user, whatever DOGER_UID is, does not have, logging an error at every start.
CMD ["gunicorn", "doger.wsgi", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "4", "--access-logfile", "-", "--forwarded-allow-ips", "*", "--no-control-socket"]
