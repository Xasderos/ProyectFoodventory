"""Punto de entrada. Sirve la API en /api/* y el frontend compilado (SPA) en el resto de rutas."""

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.routers import items

app = FastAPI(
    title="Foodventory", version="0.1.0", docs_url="/api/docs", openapi_url="/api/openapi.json"
)

app.include_router(items.router)


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


# --- Frontend (solo si existe el build; en desarrollo lo sirve Vite con proxy a /api) ---
if settings.static_dir.is_dir():
    index = settings.static_dir / "index.html"
    app.mount("/assets", StaticFiles(directory=settings.static_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        # Ficheros sueltos (favicon, manifest...) o fallback a index.html para el router del cliente.
        if path.startswith("api/"):
            raise HTTPException(404, "Not Found")
        f = (settings.static_dir / path).resolve()
        if path and f.is_file() and f.is_relative_to(settings.static_dir.resolve()):
            return FileResponse(f)
        return FileResponse(index)
