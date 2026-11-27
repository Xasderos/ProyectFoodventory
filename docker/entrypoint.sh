#!/bin/sh
# Arranque del contenedor: prepara /data, aplica migraciones, siembra y lanza la API.
# Arranca como root solo para dar /data al usuario PUID:PGID (la carpeta del host puede
# haberla creado Docker como root) y luego suelta privilegios.
set -e
cd /app
start='alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers'

if [ "$(id -u)" != 0 ]; then
  # Contenedor lanzado ya sin root (p. ej. `user:` en compose): nada que ajustar.
  exec sh -c "$start"
fi

uid="${PUID:-1000}"
gid="${PGID:-1000}"
mkdir -p /data
[ "$(stat -c %u:%g /data)" = "$uid:$gid" ] || chown -R "$uid:$gid" /data
# Suelta root con Python (siempre presente en la imagen; evita depender de setpriv/gosu).
exec python -c 'import os,sys; g,u=int(sys.argv[1]),int(sys.argv[2]); os.setgroups([]); os.setgid(g); os.setuid(u); os.execvp("sh",["sh","-c",sys.argv[3]])' "$gid" "$uid" "$start"
