FROM python:3.14.8-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.12.21 /uv /bin/uv

# git fetches the common library from the private repository. It stays in this stage: the final image does not get it.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

ENV UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY pyproject.toml uv.lock ./

# The token is a BuildKit secret: it is never written to a layer. For this one command it rewrites the ssh address of
# the common library in uv.lock to https.
RUN --mount=type=secret,id=github_token <<'EOF_RUN'
set -eu
token=$(cat /run/secrets/github_token 2>/dev/null || true)
[ -n "$token" ] || { echo 'GITHUB_TOKEN is not set: export GITHUB_TOKEN=$(gh auth token)' >&2; exit 1; }
export GIT_CONFIG_COUNT=1
export GIT_CONFIG_KEY_0="url.https://x-access-token:${token}@github.com/.insteadOf"
export GIT_CONFIG_VALUE_0="ssh://git@github.com/"
uv sync --locked --no-install-project --no-dev
EOF_RUN

COPY README.md alembic.ini ./
COPY src ./src
COPY migrations ./migrations
COPY schemas ./schemas

RUN uv sync --locked --no-dev --no-editable


FROM python:3.14.8-slim

WORKDIR /app

# the worker runs ffmpeg and ffprobe
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /app/.venv /app/.venv

# the migrations are applied by a job with this same image (alembic upgrade head),
# the publisher of the outbox needs the schemas of the events
COPY alembic.ini ./
COPY migrations ./migrations
COPY schemas ./schemas

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

RUN useradd --system --uid 10001 --no-create-home app
USER 10001

EXPOSE 8000

CMD ["uvicorn", "--factory", "video_processing.bootstrap:create_app", \
    "--host", "0.0.0.0", "--port", "8000", \
    "--timeout-graceful-shutdown", "20"]
