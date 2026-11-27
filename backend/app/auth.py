"""Acceso con contraseña única (hogar). Sin usuarios: quien conoce la contraseña entra.

Flujo: POST /api/auth/login {password} → cookie HttpOnly firmada (HMAC) de larga duración.
El middleware `require_auth` (registrado en main.py) rechaza con 401 cualquier /api/* sin cookie
válida, salvo /api/auth/* y /api/health. Si FV_PASSWORD no está definida, todo queda abierto.
"""

import asyncio
import hashlib
import hmac
import time

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.config import settings

COOKIE = "fv_session"
PUBLIC_PREFIXES = ("/api/auth/", "/api/health")
FAIL_DELAY_S = 1.0  # frena ataques de fuerza bruta (los tests lo ponen a 0)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def enabled() -> bool:
    return bool(settings.password)


def _key() -> bytes:
    raw = settings.secret_key or f"foodventory:{settings.password}"
    return hashlib.sha256(raw.encode()).digest()


def _sign(payload: str) -> str:
    return hmac.new(_key(), payload.encode(), hashlib.sha256).hexdigest()


def make_token() -> str:
    ts = str(int(time.time()))
    return f"{ts}.{_sign(ts)}"


def is_valid(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    ts, sig = token.split(".", 1)
    if not ts.isdigit() or not hmac.compare_digest(sig, _sign(ts)):
        return False
    return time.time() - int(ts) < settings.session_days * 86400


async def require_auth(request: Request, call_next):
    path = request.url.path
    if (
        enabled()
        and path.startswith("/api/")
        and not path.startswith(PUBLIC_PREFIXES)
        and not is_valid(request.cookies.get(COOKIE))
    ):
        return JSONResponse({"detail": "No autenticado"}, status.HTTP_401_UNAUTHORIZED)
    return await call_next(request)


# --- Endpoints ---


class LoginIn(BaseModel):
    password: str


@router.get("/status")
def auth_status(request: Request):
    return {
        "required": enabled(),
        "authenticated": not enabled() or is_valid(request.cookies.get(COOKIE)),
    }


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
async def login(data: LoginIn, response: Response):
    if not enabled():
        return response
    if not hmac.compare_digest(data.password.encode(), settings.password.encode()):
        await asyncio.sleep(FAIL_DELAY_S)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Contraseña incorrecta")
    response.set_cookie(
        COOKIE,
        make_token(),
        max_age=settings.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response):
    response.delete_cookie(COOKIE)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
