# Foodventory

Inventario de la cocina: qué hay, dónde está y cuándo caduca. Web app para móvil y escritorio.

## Despliegue en el servidor (Debian 13 + Docker)

```bash
# Requisitos: Docker Engine + plugin compose  (apt install docker.io docker-compose  o  repo oficial de Docker)
git clone <repo> foodventory && cd foodventory   # o copiar la carpeta
cp .env.example .env && nano .env               # pon FV_PASSWORD (y FV_PORT si no quieres 8080)
make up                                          # = mkdir -p data && docker compose up -d --build
```

Abrir `http://<ip-del-servidor>:8080`. En el móvil: menú del navegador → "Añadir a pantalla de inicio".

- **Contraseña:** `FV_PASSWORD` en `.env`, luego `make up`. Cada dispositivo la pide una vez (sesión de 1 año). Cambiarla cierra todas las sesiones.
- **Actualizar:** `git pull && make up` (las migraciones de BD se aplican solas al arrancar).
- **Backup:** `make backup` → `backups/foodventory-AAAA-MM-DD_HHMM.db`. Restaurar: parar, copiar a `data/foodventory.db`, arrancar.
- **Logs:** `make logs` · **Parar:** `make down`.
- Los datos viven en `./data/` (montado en el contenedor). El contenedor corre con uid 1000.

## Desarrollo local

```bash
make setup      # venv Python + npm install
make dev-api    # terminal 1 → API en :8000 (docs en /api/docs)
make dev-web    # terminal 2 → http://localhost:5173 (recarga en caliente)
make check      # tests + lint + typecheck + build
```

Contexto técnico y convenciones: [context.md](context.md).
