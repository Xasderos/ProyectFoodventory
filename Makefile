# Atajos de desarrollo. `make help` para ver la lista.
.PHONY: help setup dev-api dev-web test e2e lint check migration up wait deploy down logs backup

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

e2e:             ## Tests E2E (Playwright; 1.ª vez: cd frontend && npx playwright install chromium)
	cd frontend && npm run e2e

lint:            ## Lint + formato (corrige)
	$(BE) $(PY)/ruff check . --fix && $(PY)/ruff format .

check: test      ## Todo lo que debe pasar antes de desplegar
	$(BE) $(PY)/ruff check . && $(PY)/ruff format --check .
	cd frontend && npm run check && npm run build

migration:       ## Nueva migración tras cambiar models.py: make migration m="descripcion"
	$(BE) $(PY)/alembic revision --autogenerate -m "$(m)"

# --- Servidor (Docker) ---
# FV_BUILD=1 en .env ⇒ compila la imagen aquí; si no, descarga la publicada en GHCR.
FV_BUILD ?= $(shell grep -s '^FV_BUILD=' .env | cut -d= -f2)
DC = docker compose $(if $(filter 1 true,$(FV_BUILD)),-f docker-compose.yml -f docker-compose.build.yml)

up:              ## Descarga (o compila con FV_BUILD=1) y levanta el contenedor
ifneq ($(filter 1 true,$(FV_BUILD)),)
	$(DC) up -d --build
else
	$(DC) pull && $(DC) up -d
endif

wait:            ## Espera a que el contenedor esté healthy (máx. 2 min)
	@for i in $$(seq 60); do \
	  s=$$(docker inspect -f '{{.State.Health.Status}}' foodventory 2>/dev/null); \
	  [ "$$s" = healthy ] && echo "foodventory: healthy" && exit 0; sleep 2; \
	done; echo "foodventory no arranca (estado: $$s). Ver: make logs" >&2; exit 1

deploy:          ## Actualiza: git pull + up + espera a healthy
	git pull --ff-only
	$(MAKE) up wait  # nuevo make: usa el Makefile recién descargado

down:            ## Para el contenedor
	$(DC) down

logs:            ## Logs del contenedor
	$(DC) logs -f --tail=100

backup:          ## Copia la BD ahora a data/backups (además de las automáticas)
	$(DC) exec -T -u "$$(stat -c %u:%g data)" foodventory python -m app.services.backup
