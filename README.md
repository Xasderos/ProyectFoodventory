# Foodventory

Inventario de la cocina: qué hay, dónde está y cuándo caduca. Web app para móvil y escritorio.

## Despliegue con Docker Compose

Un único contenedor (API + web) con la base de datos SQLite en `./data`. GitHub Actions publica
la imagen ya compilada en GHCR (`ghcr.io/xasderos/proyectfoodventory`, amd64 y arm64), así que el
servidor solo la descarga. Funciona en cualquier Linux con Docker (pensado para Debian 13).

### 1. Requisitos

Docker Engine con el plugin Compose v2 (≥ 2.24), `git` y `make`:

```bash
# Debian/Ubuntu (o el repo oficial de Docker: https://docs.docker.com/engine/install/)
sudo apt install docker.io docker-compose git make
sudo usermod -aG docker $USER   # cerrar sesión y volver a entrar
docker compose version          # comprobar
```

Si el repositorio es **privado**, la imagen también lo es: o se hace pública en GitHub
(*Packages → proyectfoodventory → Package settings → Change visibility*), o se inicia sesión una
vez en el servidor con un token *classic* con permiso `read:packages`:

```bash
echo <TOKEN> | docker login ghcr.io -u <usuario-github> --password-stdin
```

### 2. Instalar

```bash
git clone https://github.com/Xasderos/ProyectFoodventory.git foodventory && cd foodventory
cp .env.example .env
nano .env        # como mínimo: FV_PASSWORD
make up          # descarga la imagen y arranca
make wait        # espera a que esté healthy
```

Abrir `http://<ip-del-servidor>:8080`. En el móvil: menú del navegador → «Añadir a pantalla de inicio».

Sin `make`: `docker compose pull && docker compose up -d`.

### 3. Configuración (`.env`)

| Variable | Por defecto | Para qué |
|---|---|---|
| `FV_PASSWORD` | *(vacía = sin contraseña)* | Contraseña única de acceso. Cambiarla cierra todas las sesiones. |
| `FV_PORT` | `8080` | Puerto del host. |
| `FV_BIND` | `0.0.0.0` | `127.0.0.1` para exponerla solo a un proxy inverso local. |
| `FV_IMAGE` | `ghcr.io/xasderos/proyectfoodventory:latest` | Imagen; p. ej. `…:0.14` para fijar versión. |
| `FV_BUILD` | `0` | `1` = compilar la imagen en el servidor en vez de descargarla. |
| `FV_BACKUP_HOURS` / `FV_BACKUP_KEEP` | `24` / `14` | Frecuencia de los backups automáticos y cuántos conservar (`0` = sin backups). |
| `PUID` / `PGID` | `1000` | Dueño de `./data` en el host (`id -u` / `id -g`). |
| `FV_TIMEZONE` | `Europe/Madrid` | Zona horaria del hogar. |
| `FV_COOKIE_SECURE` | `false` | `true` si se sirve por HTTPS. |
| `FV_SECRET_KEY`, `FV_SESSION_DAYS` | derivada / `365` | Firma y duración de la sesión. |

Tras cambiar `.env`: `make up`.

### 4. Operación

| Tarea | Comando |
|---|---|
| Actualizar | `make deploy` → `git pull` + descarga la imagen nueva + reinicia + espera a *healthy*. Las migraciones de BD se aplican solas. |
| Estado | `docker compose ps` (columna *healthy*) |
| Logs | `make logs` |
| Parar | `make down` |
| Backup manual | `make backup` |
| Restaurar | `make down`, copiar el backup elegido a `data/foodventory.db`, `make up` |

**Backups:** la app hace una copia consistente cada 24 h (y al arrancar si la última es más vieja)
en `data/backups/foodventory-AAAA-MM-DD_HHMMSS.db`, y borra las antiguas dejando 14. Están en el
mismo disco que los datos: conviene copiar `data/backups/` a otra máquina de vez en cuando.

Los datos viven solo en `./data/`: es lo único que hay que copiar para migrar de servidor.

### 5. Publicación de la imagen

El workflow [.github/workflows/docker.yml](.github/workflows/docker.yml) pasa tests, lint y build
en cada push y PR, y publica la imagen:

- push a `main` → `:latest` y `:sha-xxxxxxx`
- tag `v0.14.0` (semver completo) → `:0.14.0` y `:0.14`

```bash
git tag v0.14.0 && git push --tags
```

Compilar en el servidor en vez de descargar: `FV_BUILD=1` en `.env` y `make up` (usa
`docker-compose.build.yml`).

### 6. HTTPS (opcional)

Necesario para el dictado por voz en el móvil (el navegador solo lo permite en contexto seguro).
Con un proxy inverso en el mismo servidor, p. ej. Caddy:

```caddyfile
foodventory.midominio.es {
    reverse_proxy 127.0.0.1:8080
}
```

y en `.env`: `FV_BIND=127.0.0.1` y `FV_COOKIE_SECURE=true`.

## Desarrollo local

```bash
make setup      # venv Python + npm install
make dev-api    # terminal 1 → API en :8000 (docs en /api/docs)
make dev-web    # terminal 2 → http://localhost:5173 (recarga en caliente)
make check      # tests + lint + typecheck + build
```
