# Backend image for the Compose stack (deploy/compose/compose.yaml). Build context: repo root.
#
# The database is Postgres, the data lives in volumes and S3, and every setting comes from
# the environment — the image itself carries no state and no configuration.

FROM python:3.12.11-slim-bookworm

# libmagic1: an upload's type is its content (app/services/uploads.py).
# curl: the container's healthcheck.
# No Java: the printed pairing list is drawn in Python (app/pairing/pdf.py).
RUN apt-get update \
 && apt-get install -y --no-install-recommends libmagic1 curl \
 && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.11.11 /uv /uvx /bin/

WORKDIR /app
# UV_PYTHON_DOWNLOADS=0: the image's Python, never one uv fetches.
ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=0

# The dependencies are a layer of their own, built from the lock alone: a change to the
# code reuses it, only a change to pyproject.toml or uv.lock rebuilds it. The cache mount
# keeps downloaded wheels across builds, so a lock change fetches only what changed.
# `--no-install-project`, and no second `uv sync` after the code: pyproject.toml has no
# [build-system], so uv treats the API as a virtual project and never installs it — the
# code runs from /app (WORKDIR) as it is copied below.
COPY api/pyproject.toml api/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

COPY api/alembic.ini ./
COPY api/alembic ./alembic
COPY api/app ./app
# The areas of the MCP endpoint are read from the workspace's declaration (app/mcp_areas.py
# finds it two levels above the package, as in the repository).
COPY web/src/lib/workspace.json /web/src/lib/workspace.json
# The fake SAP Sailing staging runs beside the site (compose.yaml, service `sap-fake`).
COPY api/sap_fake ./sap_fake
COPY deploy/compose/api-init.sh /usr/local/bin/api-init
RUN chmod +x /usr/local/bin/api-init

# No uploads directory: in this stack every file is in S3 (compose.yaml, SBL_STORAGE).
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
  CMD curl -fsS http://127.0.0.1:8000/health || exit 1

# SBL_API_WORKERS uvicorn processes (issue #100, compose.yaml sets it): a league's standings
# are computed in Python, CPU-bound, so one process queues a matchday's spectators. The
# processes hear each other's live changes over Postgres NOTIFY (app/live.py), and one of
# them runs the periodic loops, the holder of an advisory lock (app/background.py).
#
# X-Forwarded-For is believed only from Docker's private networks, where the web container's
# Caddy sits (it resolves the visitor's address and sends just that, deploy/compose/Caddyfile);
# the api's port is published nowhere. Not '*' (REVIEW_2027-01 B.4): the address is what
# per-visitor limits count. SBL_FORWARDED_ALLOW_IPS for a network outside these ranges.
ENV SBL_FORWARDED_ALLOW_IPS="172.16.0.0/12,192.168.0.0/16,10.0.0.0/8"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips \"$SBL_FORWARDED_ALLOW_IPS\" --workers \"${SBL_API_WORKERS:-2}\""]
