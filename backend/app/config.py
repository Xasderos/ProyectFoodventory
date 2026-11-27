"""Configuración central. Todo valor ajustable se lee de variables de entorno (prefijo FV_)."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FV_", env_file=".env", extra="ignore")

    # Ruta del fichero SQLite. En Docker apunta al volumen persistente /data.
    database_url: str = "sqlite:///./data/foodventory.db"
    # Carpeta con el frontend compilado (Vite build). Si no existe, solo se sirve la API.
    static_dir: Path = Path(__file__).resolve().parent.parent / "static"

    # --- Acceso (ver app/auth.py) ---
    # Contraseña de acceso. Vacía/sin definir = app abierta (solo recomendable en desarrollo).
    password: str | None = None
    # Clave para firmar la cookie de sesión. Si no se define se deriva de la contraseña
    # (cambiar la contraseña cierra todas las sesiones).
    secret_key: str | None = None
    # Días que dura la sesión en un dispositivo antes de volver a pedir contraseña.
    session_days: int = 365
    # Marcar la cookie como Secure (solo se envía por HTTPS). Activar si se sirve con TLS.
    cookie_secure: bool = False

    # Zona horaria de "hoy" (fecha de compra de los lotes, caducidades calculadas en servidor).
    timezone: str = "Europe/Madrid"
    # Idioma(s) de Tesseract para leer tickets (paquete tesseract-ocr-<lang> en la imagen).
    ocr_lang: str = "spa"

    # --- Backups automáticos (services/backup.py) ---
    # Horas mínimas entre copias y cuántas conservar (0 = desactivados).
    backup_hours: int = 24
    backup_keep: int = 14


settings = Settings()


def today() -> date:
    """Fecha de hoy en la zona horaria del hogar (el contenedor suele ir en UTC)."""
    return datetime.now(ZoneInfo(settings.timezone)).date()
