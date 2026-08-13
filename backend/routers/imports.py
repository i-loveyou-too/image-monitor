from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

import schemas
from database import get_db
from import_targets import build_preview, confirm_import
from routers.sellers import _seller_to_out

router = APIRouter(prefix="/imports", tags=["imports"])


@router.post("/preview", response_model=schemas.ImportPreviewOut)
async def preview_import(file: UploadFile = File(...), db: Session = Depends(get_db)):
    content = await file.read()
    try:
        return build_preview(db, file.filename or "upload", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/confirm", response_model=schemas.ImportConfirmOut)
def confirm_import_rows(payload: schemas.ImportConfirmIn, db: Session = Depends(get_db)):
    return confirm_import(db, payload, _seller_to_out)
