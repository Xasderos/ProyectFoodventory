"""Configuración central. Todo valor ajustable se lee de variables de entorno (prefijo FV_)."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FV_", env_file=".env", extra="ignore")

    # Ruta del fichero SQLite. En Docker apunta al volumen persistente /data.
    database_url: str = "sqlite:///./data/foodventory.db"
    # Carpeta con el frontend compilado (Vite build). Si no existe, solo se sirve la API.
    static_dir: Path = Path(__file__).resolve().parent.parent / "static"


settings = Settings()
