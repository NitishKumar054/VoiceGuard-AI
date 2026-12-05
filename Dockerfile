# Stage 1: Build React + Vite + TypeScript frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /app/src/frontend
COPY src/frontend/package.json src/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY src/frontend/ ./
RUN npm run build

# Stage 2: Production Python runtime
FROM python:3.14-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VOICEGUARD_DB_PATH=/app/data/voiceguard.db \
    VOICEGUARD_SEED_ON_STARTUP=true

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip==26.3 && \
    pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY data/ ./data/
COPY tests/ ./tests/
COPY benchmarks/ ./benchmarks/
COPY --from=frontend-builder /app/src/frontend/dist ./src/frontend/dist

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
