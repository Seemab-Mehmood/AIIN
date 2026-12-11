FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AIIN_HOST=0.0.0.0 \
    AIIN_PORT=8080

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir \
    fastapi>=0.115.0 \
    "uvicorn[standard]>=0.32.0" \
    python-multipart>=0.0.12 \
    chromadb>=0.6.0 \
    cryptography>=43.0.0 \
    pypdf>=5.0.0 \
    python-docx>=1.1.2 \
    httpx>=0.27.0 \
    pydantic>=2.9.0

COPY backend /app/backend
COPY frontend /app/frontend
COPY skills /app/skills
COPY AGENTS.md /app/AGENTS.md
COPY DEPLOY_LIVE.md /app/DEPLOY_LIVE.md
COPY start_aiin.bat /app/start_aiin.bat
COPY start_aiin.ps1 /app/start_aiin.ps1
COPY docker-compose.yml /app/docker-compose.yml
COPY railway.json /app/railway.json

# Clean, empty custom-data-only runtime directories (zero fabricated/example data)
RUN mkdir -p /app/data /app/exports

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD curl -fsS http://127.0.0.1:${PORT:-8080}/healthz || exit 1

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
