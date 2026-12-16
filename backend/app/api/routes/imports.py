from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from sqlalchemy import delete, select

from ...core.cache import invalidate_user
from ...core.config import get_settings
from ...models import ImportBatch, Transaction
from ...schemas import ColumnMapping, ImportBatchOut, ImportPreview, ImportResult
from ...services import importer
from ...services.duplicates import flag_duplicate_candidates
from ...services.pdf_statement import pdf_to_csv
from ...services.recurring import sync_subscriptions
from ..deps import DB, CurrentUser, owned_or_404

router = APIRouter(tags=["imports"])

ALLOWED_EXTENSIONS = (".csv", ".txt", ".pdf")


async def _read_upload(file: UploadFile) -> bytes:
    if not file.filename or not file.filename.lower().endswith(ALLOWED_EXTENSIONS):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Upload a CSV or PDF statement. For Excel files, export the sheet as CSV first.",
        )
    limit = get_settings().max_upload_bytes
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds the {get_settings().max_upload_mb} MB limit."
        )
    return raw


def _as_csv(raw: bytes, filename: str | None, password: str | None) -> bytes:
    return pdf_to_csv(raw, password) if (filename or "").lower().endswith(".pdf") else raw


@router.post("/imports/preview", response_model=ImportPreview)
async def preview_import(user: CurrentUser, file: UploadFile = File(...), pdf_password: str | None = Form(None)):
    raw = await _read_upload(file)
    try:
        return importer.preview(_as_csv(raw, file.filename, pdf_password))
    except importer.ImportError_ as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None


@router.post("/imports", response_model=ImportResult)
async def import_statement(
    user: CurrentUser,
    db: DB,
    file: UploadFile = File(...),
    account: str = Form("Imported statement", max_length=120),
    date_column: str | None = Form(None),
    description_column: str | None = Form(None),
    amount_column: str | None = Form(None),
    debit_column: str | None = Form(None),
    credit_column: str | None = Form(None),
    account_column: str | None = Form(None),
    pdf_password: str | None = Form(None),
):
    raw = await _read_upload(file)
    mapping = ColumnMapping(
        date=date_column,
        description=description_column,
        amount=amount_column,
        debit=debit_column,
        credit=credit_column,
        account=account_column,
    )
    try:
        outcome = importer.import_rows(
            db,
            user.id,
            _as_csv(raw, file.filename, pdf_password),
            file.filename or "upload.csv",
            account.strip() or "Imported statement",
            mapping,
        )
        if outcome.imported:
            flag_duplicate_candidates(db, user.id)
            sync_subscriptions(db, user.id)
        db.commit()
    except importer.ImportError_ as exc:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    invalidate_user(user.id)
    return ImportResult(
        batch_id=outcome.batch.id if outcome.batch else None,
        filename=file.filename or "upload.csv",
        rows_seen=outcome.rows_seen,
        imported=outcome.imported,
        duplicates=outcome.duplicates,
        zero_amount=outcome.zero_amount,
        invalid_rows=outcome.invalid,
        errors=outcome.errors,
    )


@router.get("/imports", response_model=list[ImportBatchOut])
def import_history(user: CurrentUser, db: DB):
    return db.scalars(
        select(ImportBatch).where(ImportBatch.user_id == user.id).order_by(ImportBatch.created_at.desc())
    ).all()


@router.delete("/imports/{batch_id}")
def undo_import(batch_id: int, user: CurrentUser, db: DB):
    """Remove every transaction that came from one import."""
    batch = owned_or_404(db, ImportBatch, batch_id, user, "Import")
    result = db.execute(
        delete(Transaction).where(Transaction.user_id == user.id, Transaction.import_batch_id == batch.id)
    )
    db.delete(batch)
    db.flush()
    flag_duplicate_candidates(db, user.id)
    sync_subscriptions(db, user.id)
    db.commit()
    invalidate_user(user.id)
    return {"deleted_transactions": result.rowcount}
