# alchemist-middleware — ships as a container (ECS/Fargate). See PROJECT_STRUCTURE.md.
FROM python:3.11-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps for grpcio/cryptography wheels are already manylinux; keep image lean.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Contracts package: in CI this comes from CodeArtifact; the build arg lets local builds
# vendor it in. Boundary shapes are never hand-declared (constitution).
COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-deps -e .

# Run as non-root; the only secrets present are short-lived STS creds injected at runtime (SE-3).
RUN useradd -m edge
USER edge

EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD python -c "import httpx,os;httpx.get(f'http://127.0.0.1:{os.getenv(\"MW_HTTP_PORT\",\"8080\")}/healthz').raise_for_status()"

CMD ["uvicorn", "alchemist_middleware.app:app", "--host", "0.0.0.0", "--port", "8080"]
