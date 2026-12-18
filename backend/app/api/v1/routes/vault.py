from __future__ import annotations

import uuid
from urllib.parse import quote

from fastapi import APIRouter, File, Header, UploadFile
from fastapi.responses import Response

from app.api.deps import DB, Owner
from app.core.config import get_settings
from app.core.errors import NotFound, ValidationFailed
from app.schemas.common import Message
from app.schemas.vault import (
    FileOut,
    RecordIn,
    RecordListItem,
    RecordOut,
    RecordUpdate,
    SummaryIn,
    SummaryOut,
    SummaryPreview,
)
from app.services import idempotency as idem
from app.services import summaries as summary_svc
from app.services import vault as vault_svc

router = APIRouter(prefix="/vault", tags=["vault"])


@router.get("/records", response_model=list[RecordListItem])
async def list_records(user: Owner, db: DB) -> list[RecordListItem]:
    return await vault_svc.list_records(db, user)


@router.post("/records", response_model=RecordOut, status_code=201)
async def create_record(
    data: RecordIn,
    user: Owner,
    db: DB,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> RecordOut:
    if (existing := await idem.claim(db, user, idempotency_key, "record")) is not None:
        return await vault_svc.to_out(db, await vault_svc.get_owned_record(db, user, existing))
    record = await vault_svc.create_record(db, user, data)
    await idem.remember(db, user, idempotency_key, record.id)
    return await vault_svc.to_out(db, record)


@router.get("/records/{record_id}", response_model=RecordOut)
async def get_record(record_id: uuid.UUID, user: Owner, db: DB) -> RecordOut:
    return await vault_svc.to_out(db, await vault_svc.get_owned_record(db, user, record_id))


@router.patch("/records/{record_id}", response_model=RecordOut)
async def update_record(record_id: uuid.UUID, data: RecordUpdate, user: Owner, db: DB) -> RecordOut:
    record = await vault_svc.get_owned_record(db, user, record_id)
    await vault_svc.update_record(db, user, record, data)
    return await vault_svc.to_out(db, record)


@router.delete("/records/{record_id}", response_model=Message)
async def delete_record(record_id: uuid.UUID, user: Owner, db: DB) -> Message:
    record = await vault_svc.get_owned_record(db, user, record_id)
    await vault_svc.delete_record(db, user, record)
    return Message(message="Record deleted")


@router.post("/records/{record_id}/files", response_model=FileOut, status_code=201)
async def upload_file(record_id: uuid.UUID, user: Owner, db: DB, file: UploadFile = File(...)) -> FileOut:
    record = await vault_svc.get_owned_record(db, user, record_id)
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValidationFailed("File is too large")
    rf = await vault_svc.add_file(
        db, user, record, filename=file.filename or "file", content_type=file.content_type or "", data=data
    )
    await db.flush()
    return vault_svc.file_out(rf, vault_svc.record_key(record))


@router.get("/records/{record_id}/files/{file_id}")
async def download_own_file(record_id: uuid.UUID, file_id: uuid.UUID, user: Owner, db: DB) -> Response:
    record = await vault_svc.get_owned_record(db, user, record_id)
    name, ctype, data = await vault_svc.read_file(record, file_id)
    return Response(
        data,
        media_type=ctype,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "no-store",
        },
    )


@router.delete("/records/{record_id}/files/{file_id}", response_model=Message)
async def delete_file(record_id: uuid.UUID, file_id: uuid.UUID, user: Owner, db: DB) -> Message:
    record = await vault_svc.get_owned_record(db, user, record_id)
    await vault_svc.delete_file(db, record, file_id)
    return Message(message="File deleted")


# ---- public summary -----------------------------------------------------------------------


@router.post("/records/{record_id}/summary/preview", response_model=SummaryPreview)
async def preview_summary(record_id: uuid.UUID, data: SummaryIn, user: Owner, db: DB) -> SummaryPreview:
    record = await vault_svc.get_owned_record(db, user, record_id)
    return summary_svc.preview(user, record, data)


@router.put("/records/{record_id}/summary", response_model=SummaryOut)
async def save_summary(record_id: uuid.UUID, data: SummaryIn, user: Owner, db: DB) -> SummaryOut:
    record = await vault_svc.get_owned_record(db, user, record_id)
    return summary_svc.to_out(await summary_svc.save_draft(db, user, record, data))


@router.post("/records/{record_id}/summary/publish", response_model=SummaryOut)
async def publish_summary(record_id: uuid.UUID, user: Owner, db: DB) -> SummaryOut:
    record = await vault_svc.get_owned_record(db, user, record_id)
    if record.summary is None:
        raise NotFound("Write and preview the summary first")
    return summary_svc.to_out(await summary_svc.publish(db, user, record.summary))


@router.post("/records/{record_id}/summary/unpublish", response_model=SummaryOut)
async def unpublish_summary(record_id: uuid.UUID, user: Owner, db: DB) -> SummaryOut:
    record = await vault_svc.get_owned_record(db, user, record_id)
    if record.summary is None:
        raise NotFound("No summary")
    return summary_svc.to_out(await summary_svc.unpublish(db, user, record.summary))
