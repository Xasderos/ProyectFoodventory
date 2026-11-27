# Atajos de desarrollo. `make help` para ver la lista.
.PHONY: help setup dev-api dev-web test lint check migration up down logs backup

BE = cd backend &&
PY = .venv/bin

help:            ## Lista de comandos
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

setup:           ## Instala dependencias (venv + npm)
	$(BE) python3 -m venv .venv && $(PY)/pip install -q -r requirements-dev.txt
	cd frontend && npm install

dev-api:         ## Backend con recarga en :8000
	$(BE) $(PY)/alembic upgrade head && $(PY)/python -m app.seed && $(PY)/uvicorn app.main:app --reload --port 8000

dev-web:         ## Frontend con recarga en :5173 (proxy /api -> :8000)
	cd frontend && npm run dev

test:            ## Tests del backend
	$(BE) $(PY)/pytest -q

lint:            ## Lint + formato (corrige)
	$(BE) $(PY)/ruff check . --fix && $(PY)/ruff format .

check: test      ## Todo lo que debe pasar antes de desplegar
	$(BE) $(PY)/ruff check . && $(PY)/ruff format --check .
	cd frontend && npm run check && npm run build

migration:       ## Nueva migración tras cambiar models.py: make migration m="descripcion"
	$(BE) $(PY)/alembic revision --autogenerate -m "$(m)"

up:              ## Construye y levanta en Docker (en el servidor)
	mkdir -p data  # si lo crea Docker queda como root y el contenedor (uid 1000) no puede escribir
	docker compose up -d --build

down:            ## Para el contenedor
	docker compose down

logs:            ## Logs del contenedor
	docker compose logs -f --tail=100

backup:          ## Copia consistente de la BD a ./backups (con la app en marcha)
	mkdir -p backups
	docker compose exec -T foodventory python -c "import sqlite3; s=sqlite3.connect('/data/foodventory.db'); d=sqlite3.connect('/data/backup.db'); s.backup(d); d.close()"
	mv data/backup.db backups/foodventory-$$(date +%F_%H%M).db
