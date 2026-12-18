"""Owner vault: encrypted records and files."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import (
    decrypt_bytes,
    decrypt_json,
    encrypt_bytes,
    encrypt_json,
    new_record_key,
    unwrap_record_key,
)
from app.core.errors import NotFound, ValidationFailed
from app.domain.catalog import Category, current_year, record_field_spec
from app.models.request import AccessGrant
from app.models.user import User
from app.models.vault import Record, RecordFile
from app.schemas.vault import FileOut, RecordIn, RecordListItem, RecordOut, RecordUpdate
from app.services import summaries as summary_svc
from app.services.audit import Ev, log_event
from app.services.storage import get_storage

ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "text/plain": ".txt",
    "text/csv": ".csv",
}
MAX_TEXT = 5000


def content_matches(content_type: str, data: bytes) -> bool:
    """Check the file's real contents (magic bytes), not just the name the browser sent."""
    head = data[:16]
    if content_type == "application/pdf":
        return head.startswith(b"%PDF-")
    if content_type == "image/png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/jpeg":
        return head.startswith(b"\xff\xd8\xff")
    if content_type == "image/webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if content_type in ("text/plain", "text/csv"):
        if b"\x00" in data[:65536] or head.startswith((b"MZ", b"\x7fELF", b"%PDF", b"PK\x03\x04")):
            return False
        try:
            data[:65536].decode("utf-8")
        except UnicodeDecodeError:
            # a multi-byte character may be cut at the 64 KB boundary; retry trimming it
            try:
                data[:65533].decode("utf-8")
            except UnicodeDecodeError:
                return False
        return True
    return False


def _aad(record_id: uuid.UUID) -> str:
    return f"record:{record_id}"


_ENTRY = re.compile(r"^\s*(\d{4})\s*[:\-]\s*([0-9][0-9,]*(?:\.\d{1,2})?)\s*$")
MAX_AMOUNT = 1_000_000_000_000  # 1 trillion in any currency: anything above is a typo


def _check_entries(text: str) -> str | None:
    """Financial entries: one "YEAR: AMOUNT" per line, non-negative, sensible years."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return "Add at least one entry, e.g. 2023: 54,000"
    this_year = current_year()
    for n, line in enumerate(lines, 1):
        m = _ENTRY.match(line)
        if not m:
            return f"Line {n}: write each entry as YEAR: AMOUNT, e.g. 2023: 54,000"
        year, amount = int(m.group(1)), float(m.group(2).replace(",", ""))
        if not 1950 <= year <= this_year + 1:
            return f"Line {n}: the year must be between 1950 and {this_year + 1}"
        if amount > MAX_AMOUNT:
            return f"Line {n}: that amount is too large"
    return None


def validate_fields(category: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Check every field and report all problems at once, in form order."""
    spec = record_field_spec(Category(category))
    unknown = [k for k in fields if k not in spec]
    if unknown:
        raise ValidationFailed(f"Unknown field '{unknown[0]}' for category {category}")
    clean: dict[str, Any] = {}
    problems: list[str] = []
    for key, f in spec.items():
        value = fields.get(key)
        if isinstance(value, str):
            value = value.strip()  # "   " is empty, not a value
        if value in (None, ""):
            if f.get("required"):
                problems.append(f"Fill in {f['label'].split(' (')[0].lower()}.")
            continue
        if f["type"] == "number":
            try:
                num = float(value)
            except (TypeError, ValueError):
                problems.append(f"{f['label']} must be a number.")
                continue
            lo, hi = f.get("min"), f.get("max")
            if (lo is not None and num < lo) or (hi is not None and num > hi):
                problems.append(f"{f['label']} must be between {lo} and {hi}.")
                continue
            value = int(num) if num.is_integer() else num
        elif f["type"] == "select":
            if value not in f["options"]:
                problems.append(f"{f['label']} must be one of {', '.join(f['options'])}.")
                continue
        else:
            value = str(value)
            if len(value) > MAX_TEXT:
                problems.append(f"{f['label']} can be at most {MAX_TEXT:,} characters.")
                continue
            if f.get("format") == "year_amount_lines" and (problem := _check_entries(value)):
                problems.append(problem + ".")
                continue
        clean[key] = value
    if problems:
        raise ValidationFailed(" ".join(problems))
    return clean


def _validate_all(label: str | None, category: str, fields: dict[str, Any] | None) -> dict[str, Any]:
    """Name and fields checked together, so the owner sees every problem in one message."""
    problems = ["Enter name for this record."] if label is not None and not label.strip() else []
    clean: dict[str, Any] = {}
    if fields is not None:
        try:
            clean = validate_fields(category, fields)
        except ValidationFailed as e:
            problems.append(e.message)
    if problems:
        raise ValidationFailed(" ".join(problems))
    return clean


def record_key(record: Record) -> bytes:
    return unwrap_record_key(str(record.id), record.wrapped_key, record.key_id)


def decrypt_record(record: Record, dek: bytes | None = None) -> dict[str, Any]:
    dek = dek or record_key(record)
    return decrypt_json(dek, record.ciphertext, _aad(record.id))


def file_out(f: RecordFile, dek: bytes) -> FileOut:
    name = decrypt_bytes(dek, f.name_ciphertext, f"filename:{f.id}").decode()
    return FileOut(id=f.id, name=name, content_type=f.content_type, size_bytes=f.size_bytes, created_at=f.created_at)


async def active_access_counts(db: AsyncSession, record_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, int]:
    ids = list(record_ids)
    if not ids:
        return {}
    now = datetime.now(UTC)
    rows = await db.execute(
        select(AccessGrant.record_id, func.count())
        .where(AccessGrant.record_id.in_(ids), AccessGrant.revoked_at.is_(None), AccessGrant.expires_at > now)
        .group_by(AccessGrant.record_id)
    )
    return {rid: n for rid, n in rows.all()}


async def get_owned_record(db: AsyncSession, owner: User, record_id: uuid.UUID) -> Record:
    record = await db.get(Record, record_id)
    if record is None or record.owner_id != owner.id:
        raise NotFound("Record not found")
    return record


async def to_out(db: AsyncSession, record: Record) -> RecordOut:
    dek = record_key(record)
    data = decrypt_record(record, dek)
    counts = await active_access_counts(db, [record.id])
    return RecordOut(
        id=record.id,
        category=record.category,
        label=data["label"],
        fields=data.get("fields", {}),
        files=[file_out(f, dek) for f in sorted(record.files, key=lambda x: x.created_at)],
        summary=summary_svc.to_out(record.summary) if record.summary else None,
        active_access=counts.get(record.id, 0),
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


async def list_records(db: AsyncSession, owner: User) -> list[RecordListItem]:
    records = (
        await db.scalars(select(Record).where(Record.owner_id == owner.id).order_by(Record.created_at.desc()))
    ).all()
    counts = await active_access_counts(db, [r.id for r in records])
    items = []
    for r in records:
        data = decrypt_record(r)
        items.append(
            RecordListItem(
                id=r.id,
                category=r.category,
                label=data["label"],
                file_count=len(r.files),
                summary_status=r.summary.status if r.summary else None,
                summary_text=r.summary.text if r.summary else None,
                active_access=counts.get(r.id, 0),
                updated_at=r.updated_at,
            )
        )
    return items


async def create_record(db: AsyncSession, owner: User, data: RecordIn) -> Record:
    fields = _validate_all(data.label, data.category, data.fields)
    record_id = uuid.uuid4()
    dek, wrapped = new_record_key(str(record_id))
    record = Record(
        id=record_id,
        owner_id=owner.id,
        category=data.category.value,
        wrapped_key=wrapped.wrapped,
        key_id=wrapped.key_id,
        ciphertext=encrypt_json(dek, {"label": data.label.strip(), "fields": fields}, _aad(record_id)),
        files=[],
        summary=None,
    )
    db.add(record)
    await db.flush()
    await log_event(
        db,
        owner_id=owner.id,
        actor_id=owner.id,
        actor_label="You",
        event_type=Ev.RECORD_CREATED,
        detail="You added a record",
        record_id=record.id,
        meta={"category": record.category},
    )
    return record


async def update_record(db: AsyncSession, owner: User, record: Record, data: RecordUpdate) -> Record:
    dek = record_key(record)
    current = decrypt_record(record, dek)
    if data.label is not None:
        _validate_all(data.label, record.category, None)
        current["label"] = data.label.strip()
    if data.fields is not None:
        current["fields"] = validate_fields(record.category, data.fields)
    record.ciphertext = encrypt_json(dek, current, _aad(record.id))
    record.version += 1
    record.updated_at = datetime.now(UTC)
    await log_event(
        db,
        owner_id=owner.id,
        actor_id=owner.id,
        actor_label="You",
        event_type=Ev.RECORD_UPDATED,
        detail="You edited a record",
        record_id=record.id,
    )
    return record


async def delete_record(db: AsyncSession, owner: User, record: Record) -> None:
    storage = get_storage()
    for f in record.files:
        await storage.delete(f.storage_key)
    await log_event(
        db,
        owner_id=owner.id,
        actor_id=owner.id,
        actor_label="You",
        event_type=Ev.RECORD_DELETED,
        detail="You deleted a record and ended its access",
        meta={"category": record.category},
    )
    await db.delete(record)


async def add_file(
    db: AsyncSession, owner: User, record: Record, *, filename: str, content_type: str, data: bytes
) -> RecordFile:
    s = get_settings()
    if content_type not in ALLOWED_TYPES:
        raise ValidationFailed("Allowed files: PDF, PNG, JPEG, WEBP, TXT, CSV")
    if not content_matches(content_type, data):
        kind = ALLOWED_TYPES[content_type].lstrip(".").upper()
        raise ValidationFailed(f"This file isn't a valid {kind}. Its contents don't match its type.")
    if len(data) == 0:
        raise ValidationFailed("The file is empty")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise ValidationFailed(f"Files can be at most {s.max_upload_mb} MB")
    if len(record.files) >= 20:
        raise ValidationFailed("A record can hold at most 20 files")

    dek = record_key(record)
    file_id = uuid.uuid4()
    key = f"records/{record.id}/{file_id}.bin"
    await get_storage().put(key, encrypt_bytes(dek, data, f"file:{record.id}:{file_id}"))
    rf = RecordFile(
        id=file_id,
        record_id=record.id,
        storage_key=key,
        name_ciphertext=encrypt_bytes(dek, filename[:255].encode(), f"filename:{file_id}"),
        content_type=content_type,
        size_bytes=len(data),
        created_at=datetime.now(UTC),
    )
    db.add(rf)
    record.files.append(rf)
    await log_event(
        db,
        owner_id=owner.id,
        actor_id=owner.id,
        actor_label="You",
        event_type=Ev.FILE_ADDED,
        detail="You uploaded a file",
        record_id=record.id,
    )
    return rf


async def read_file(record: Record, file_id: uuid.UUID) -> tuple[str, str, bytes]:
    f = next((x for x in record.files if x.id == file_id), None)
    if f is None:
        raise NotFound("File not found")
    dek = record_key(record)
    blob = await get_storage().get(f.storage_key)
    data = decrypt_bytes(dek, blob, f"file:{record.id}:{f.id}")
    name = decrypt_bytes(dek, f.name_ciphertext, f"filename:{f.id}").decode()
    return name, f.content_type, data


async def delete_file(db: AsyncSession, record: Record, file_id: uuid.UUID) -> None:
    f = next((x for x in record.files if x.id == file_id), None)
    if f is None:
        raise NotFound("File not found")
    await get_storage().delete(f.storage_key)
    record.files.remove(f)
    await db.delete(f)
