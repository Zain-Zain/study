FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
# libgomp1: onnxruntime (fastembed) needs it on slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /frontend/dist /app/static

# bake the embedding model into the image so the first search doesn't download it
ENV FASTEMBED_CACHE_PATH=/app/fastembed_cache
RUN python -c "from app.retrieval.embed import MODEL_NAME; from fastembed import TextEmbedding; TextEmbedding(MODEL_NAME)"

ENV PYTHONUNBUFFERED=1 \
    AUTH_MODE=password \
    CORS_ORIGINS='["https://study.zainsajid.dev"]' \
    STATIC_DIR=/app/static \
    UPLOADS_DIR=/tmp/uploads \
    JOBS_WORKER_ENABLED=true
EXPOSE 8080
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]
