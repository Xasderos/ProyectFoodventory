"""Tickets de la compra: /api/receipts. Solo lee: el frontend revisa y añade con la API normal."""

from fastapi import APIRouter, HTTPException, Request, status
from starlette.concurrency import run_in_threadpool

from app.schemas import ReceiptLine, ReceiptOut
from app.services import receipts

router = APIRouter(prefix="/api/receipts", tags=["receipts"])
MAX_BYTES = 15 * 1024 * 1024


@router.post("/scan", response_model=ReceiptOut)
async def scan(request: Request):
    """Cuerpo = la imagen tal cual (Content-Type image/*). Devuelve las líneas interpretadas."""
    if not request.headers.get("content-type", "").startswith("image/"):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Envía una imagen")
    image = await request.body()
    if not image or len(image) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Imagen vacía o > 15 MB")
    try:
        text = await run_in_threadpool(receipts.ocr, image)
    except receipts.OcrUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
    except Exception as e:  # noqa: BLE001 — el binario puede fallar de muchas formas
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"No se pudo leer: {e}") from e
    lines = [ReceiptLine(**vars(line)) for line in receipts.parse(text)]
    return ReceiptOut(lines=lines, text=text)
