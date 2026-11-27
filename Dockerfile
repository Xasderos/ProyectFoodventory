# Imagen única: compila el frontend y lo sirve FastAPI junto con la API.

# ---- 1) Build del frontend ----
FROM node:22-alpine AS frontend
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
# Usuario sin privilegios (uid 1000 = usuario habitual del host); /data es el volumen con la BD.
RUN useradd --uid 1000 --create-home fv && mkdir -p /data && chown fv:fv /data
USER fv
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
# Aplica migraciones pendientes y arranca. 1 worker: suficiente y seguro con SQLite.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
