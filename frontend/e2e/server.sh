#!/bin/sh
# Servidor de los E2E: build del frontend + backend en el puerto $1 con una BD nueva.
set -e
cd "$(dirname "$0")/.."
npm run build --silent
DB_DIR=$(mktemp -d)
export FV_DATABASE_URL="sqlite:///$DB_DIR/e2e.db" FV_STATIC_DIR="$PWD/dist" FV_PASSWORD= \
  FV_BACKUP_HOURS=0
cd ../backend
.venv/bin/alembic upgrade head
.venv/bin/python -m app.seed
exec .venv/bin/uvicorn app.main:app --port "$1" --log-level warning
