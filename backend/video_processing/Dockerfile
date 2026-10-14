FROM python:3.14.8-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.21 /uv /bin/uv

WORKDIR /app

ENV UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev

COPY README.md ./
COPY src ./src

RUN uv sync --frozen --no-dev --no-editable

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

RUN useradd --system --uid 10001 --no-create-home app
USER 10001

EXPOSE 8000

CMD ["uvicorn", "--factory", "video_processing.bootstrap:create_app", \
    "--host", "0.0.0.0", "--port", "8000", \
    "--timeout-graceful-shutdown", "20"]
