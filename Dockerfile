# syntax=docker/dockerfile:1

# ---- Build stage: install dependencies and download model weights ----
FROM python:3.11-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    MODEL_DIR=/app/models \
    HF_HOME=/app/models/hf

WORKDIR /app

# Install dependencies first, so this layer is cached when only code changes.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project --extra finbert --extra llm

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra finbert --extra llm

# Download FinBERT weights and the word list now, so the app starts fast.
# The word list's public link is sometimes over its download quota; the
# build then carries on and the app fetches the list on first use.
RUN /app/.venv/bin/earnings-sentiment download-models --word-list-optional

# ---- Runtime stage: small image, non-root user ----
FROM python:3.11-slim AS runtime

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --no-create-home app

WORKDIR /app
COPY --from=builder --chown=app:app /app /app
RUN mkdir -p /app/data && chown app:app /app/data

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8000 \
    DATA_DIR=/app/data \
    MODEL_DIR=/app/models \
    HF_HOME=/app/models/hf \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/health', timeout=4)" || exit 1

# The same image runs the API (default) or the worker:
#   docker run IMAGE                              -> API on $PORT
#   docker run IMAGE earnings-sentiment worker    -> daily worker
CMD ["earnings-sentiment", "serve"]
