# Estágio 1: instala as dependências com uv. Fica fora da imagem final.
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv

# Bytecode pré-compilado acelera a inicialização; copy evita links para o cache do uv.
# UV_CACHE_DIR sobrescreve o cache-dir do pyproject, que aponta para a pasta do projeto.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/root/.cache/uv

WORKDIR /app

# Só os arquivos de dependência primeiro: enquanto eles não mudam, o Docker reaproveita
# esta camada e não reinstala tudo a cada alteração no código.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project


# Estágio 2: imagem final, só com o Python, o virtualenv e o código.
FROM python:3.12-slim

RUN useradd --create-home --uid 1000 app

WORKDIR /app

COPY --from=builder /app/.venv /app/.venv
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY docker/start.sh ./start.sh

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

USER app

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${PORT:-8000}/health')"

CMD ["./start.sh"]
