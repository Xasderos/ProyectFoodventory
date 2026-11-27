"""Punto de entrada. Sirve la API en /api/* y el frontend compilado (SPA) en el resto de rutas."""

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import auth
from app.config import settings
from app.routers import consumption, items, products, receipts, recipes, shopping
from app.services import backup


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(backup.loop()) if backup.enabled() else None
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="Foodventory",
    version="0.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.middleware("http")(auth.require_auth)
app.include_router(auth.router)
app.include_router(items.router)
app.include_router(shopping.router)
app.include_router(products.router)
app.include_router(receipts.router)
app.include_router(consumption.router)
app.include_router(recipes.router)

if not auth.enabled():
    logging.getLogger("uvicorn.error").warning(
        "FV_PASSWORD no definida: la app está abierta sin contraseña."
    )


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
