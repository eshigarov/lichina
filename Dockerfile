FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

# EXTRAS lets the Postgres build install the driver without pulling NER models.
ARG EXTRAS=""
RUN pip install --no-cache-dir ".${EXTRAS}"

RUN useradd --create-home --uid 10001 lichina \
    && mkdir -p /data && chown lichina:lichina /data
USER lichina

ENV LICHINA_DB=/data/vault.db
EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8787/healthz')"

CMD ["lichina", "serve", "--host", "0.0.0.0", "--port", "8787"]
