FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app

# dependencies first for layer caching
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --extra embed --no-install-project

COPY src ./src
COPY profiles ./profiles
COPY sources ./sources
COPY config.example.json ./
RUN uv sync --frozen --no-dev --extra embed

RUN useradd --create-home herald && mkdir -p /app/data && chown herald /app/data
USER herald
VOLUME ["/app/data"]

# Mount your config at /app/config.json and pass secrets as environment variables.
ENTRYPOINT ["uv", "run", "--no-sync", "herald", "--config", "/app/config.json"]
CMD ["run"]
