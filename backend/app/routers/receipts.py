"""Tickets de la compra: /api/receipts. Solo lee: el frontend revisa y añade con la API normal."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db import get_db
from app.models import Product
from app.schemas import ReceiptLine, ReceiptOut
from app.services import receipt_names, receipts

router = APIRouter(prefix="/api/receipts", tags=["receipts"])
DB = Annotated[Session, Depends(get_db)]
MAX_BYTES = 15 * 1024 * 1024


@router.post("/scan", response_model=ReceiptOut)
async def scan(request: Request, db: DB):
    """Cuerpo = la foto (image/*) o el ticket digital (application/pdf) tal cual. Devuelve las
    líneas interpretadas."""
    kind = request.headers.get("content-type", "")
    pdf = kind.startswith("application/pdf")
    if not (pdf or kind.startswith("image/")):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Envía una foto o un PDF")
    data = await request.body()
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Fichero vacío o > 15 MB")
    try:
        rec, text = await run_in_threadpool(receipts.read_pdf if pdf else receipts.scan, data)
    except receipts.OcrUnavailable as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
    except receipts.PdfWithoutText as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    except Exception as e:  # noqa: BLE001 — el binario puede fallar de muchas formas
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"No se pudo leer: {e}") from e
    cands = receipt_names.candidates(db.scalars(select(Product)))
    for line in rec.lines:
        line.match = receipt_names.match(line.name, cands, line.raw)
    lines = [ReceiptLine(**vars(line)) for line in rec.lines]
    return ReceiptOut(lines=lines, text=text, store=rec.store, total=rec.total, sum=rec.sum)
