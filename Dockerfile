# Imagen única: compila el frontend y lo sirve FastAPI junto con la API.

# ---- 1) Build del frontend ----
# (en la plataforma del builder: el resultado es estático, no hace falta emular en multi-arch)
FROM --platform=$BUILDPLATFORM node:22-alpine AS frontend
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- 2) Runtime Python ----
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    FV_DATABASE_URL=sqlite:////data/foodventory.db
WORKDIR /app
# Tesseract + español para leer tickets de la compra (/api/receipts/scan).
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-spa \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /fe/dist ./static
RUN mkdir -p /data
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/foodventory
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=60s --start-interval=2s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
# El entrypoint da /data a PUID:PGID (def. 1000), suelta root, migra, siembra y arranca.
# 1 worker: suficiente y seguro con SQLite.
CMD ["foodventory"]
