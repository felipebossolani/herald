FROM python:3.12-slim AS base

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
COPY docs/schemas ./docs/schemas
COPY config.example.json .env.example ./
RUN uv sync --frozen --no-dev --extra embed

# Isolated test image: `docker build --target test -t herald:test . && docker run --rm --network none herald:test`
FROM base AS test
RUN uv sync --frozen --extra embed
COPY tests ./tests
COPY docs/brand ./docs/brand
COPY docs/integrations ./docs/integrations
COPY docs/pt-BR ./docs/pt-BR
COPY README.*.md CONTRIBUTING.md CHANGELOG.md LICENSE ./
COPY docs/*.md ./docs/
COPY .github ./.github
COPY site ./site
COPY scripts ./scripts
COPY .gitleaks.toml Dockerfile ./
CMD ["sh", "-c", "uv run --no-sync ruff check src tests && uv run --no-sync ruff format --check src tests && uv run --no-sync pytest -q"]

FROM base AS runtime
RUN useradd --create-home herald && mkdir -p /app/data && chown herald /app/data /app
USER herald
VOLUME ["/app/data"]

# Runs as any uid (`docker run --user "$(id -u):$(id -g)"`, so mounted files stay yours): the
# commands run straight from the virtualenv, with no uv cache to create, and HOME is /tmp
# (world-writable) for library caches, since a uid with no passwd entry gets HOME=/.
ENV PATH="/app/.venv/bin:$PATH" \
    HOME=/tmp

# Mount your config at /app/config.json and pass secrets as environment variables.
ENTRYPOINT ["herald", "--config", "/app/config.json"]
CMD ["run"]
