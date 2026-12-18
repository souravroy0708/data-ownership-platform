"""Public summaries: fixed fields per category, owner preview and approval."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationFailed
from app.domain.catalog import COUNTRIES, SUMMARY_FIELDS, SUMMARY_TITLES, Category
from app.models.user import User
from app.models.vault import Record, Summary, SummaryStatus
from app.schemas.vault import SummaryIn, SummaryOut, SummaryPreview
from app.services.audit import Ev, log_event
from app.services.privacy import find_problems


def normalise(category: str, data: SummaryIn) -> tuple[dict[str, Any], list[str]]:
    """Check a summary against the fixed fields for its category. Every value comes from a list
    or is a bounded number, so no free text (names, contacts, amounts) can reach the public summary."""
    problems: list[str] = []
    spec = {f["key"]: f for f in SUMMARY_FIELDS[Category(category)]}
    clean: dict[str, Any] = {}
    if data.title not in SUMMARY_TITLES[category]:
        problems.append("Choose a title from the list.")
    if data.country not in COUNTRIES:
        problems.append("Choose a country from the list.")
    for key in data.fields:
        if key not in spec:
            problems.append(f"Unknown summary field '{key}'.")
    for key, f in spec.items():
        value = data.fields.get(key)
        if isinstance(value, str):
            value = value.strip()
        if value in (None, ""):
            if f.get("required"):
                problems.append(
                    f"Choose {f['label'].lower()}." if f["type"] == "select" else f"Enter {f['label'].lower()}."
                )
            continue
        if f["type"] == "number":
            try:
                n = float(value)
            except (TypeError, ValueError):
                problems.append(f"{f['label']} must be a whole number.")
                continue
            lo, hi = f.get("min", 1), f.get("max", 60)
            if not n.is_integer() or not lo <= n <= hi:
                problems.append(f"{f['label']} must be a whole number from {lo} to {hi}.")
                continue
            clean[key] = int(n)
        elif value not in f["options"]:
            problems.append(f"Choose {f['label'].lower()} from the list.")
        else:
            clean[key] = value
    return clean, problems


def build_text(category: str, title: str, country: str, fields: dict[str, Any]) -> str:
    parts = [title.strip()]
    years = fields.get("years")
    if years:
        parts.append(f"{years} year{'s' if years != 1 else ''}")
    if category == Category.professional and fields.get("seniority"):
        parts.append(f"{fields['seniority'].lower()} level")
    if category == Category.education:
        if fields.get("level"):
            parts.append(fields["level"].lower())
        if fields.get("field"):
            parts.append(fields["field"])
    if fields.get("industry"):
        parts.append(f"{fields['industry'].lower()} industry")
    parts.append(country)
    return ", ".join(parts)


def preview(owner: User, record: Record, data: SummaryIn) -> SummaryPreview:
    fields, problems = normalise(record.category, data)
    text = build_text(record.category, data.title, data.country, fields)
    problems += find_problems(text, owner.display_name)
    return SummaryPreview(text=text, ok=not problems, problems=problems)


async def save_draft(db: AsyncSession, owner: User, record: Record, data: SummaryIn) -> Summary:
    result = preview(owner, record, data)
    if not result.ok:
        raise ValidationFailed(" ".join(result.problems))
    fields, _ = normalise(record.category, data)
    s = record.summary
    if s is None:
        s = Summary(record_id=record.id, owner_id=owner.id, category=record.category)
        db.add(s)
        record.summary = s
    else:
        await db.refresh(s, with_for_update=True)
    if s.status == SummaryStatus.removed:
        raise ValidationFailed("An administrator removed this summary. Contact support to restore it.")
    unchanged = (s.title, s.country, s.fields or {}) == (data.title.strip(), data.country, fields)
    if unchanged and s.status == SummaryStatus.published:
        return s  # a repeated save of the published version keeps it published
    s.title = data.title.strip()
    s.country = data.country
    s.industry = fields.get("industry")
    s.years = fields.get("years")
    s.fields = fields
    s.text = result.text
    s.status = SummaryStatus.draft  # any edit needs a fresh approval before it is public
    s.published_at = None
    await db.flush()
    return s


async def publish(db: AsyncSession, owner: User, s: Summary) -> Summary:
    await db.refresh(s, with_for_update=True)  # serialise double clicks / parallel tabs
    if s.status == SummaryStatus.published:
        return s  # already public: nothing to do, no duplicate history entry
    if s.status == SummaryStatus.removed:
        raise ValidationFailed("An administrator removed this summary.")
    problems = find_problems(s.text, owner.display_name)
    if problems:
        raise ValidationFailed(" ".join(problems))
    s.status = SummaryStatus.published
    s.published_at = datetime.now(UTC)
    await log_event(
        db,
        owner_id=owner.id,
        actor_id=owner.id,
        actor_label="You",
        event_type=Ev.SUMMARY_PUBLISHED,
        detail=f"You published “{s.text}”",
        record_id=s.record_id,
    )
    return s


async def unpublish(db: AsyncSession, owner: User, s: Summary) -> Summary:
    if s.status == SummaryStatus.published:
        s.status = SummaryStatus.draft
        s.published_at = None
        await log_event(
            db,
            owner_id=owner.id,
            actor_id=owner.id,
            actor_label="You",
            event_type=Ev.SUMMARY_UNPUBLISHED,
            detail=f"You unpublished “{s.text}”",
            record_id=s.record_id,
        )
    return s


def to_out(s: Summary) -> SummaryOut:
    return SummaryOut(
        id=s.id,
        record_id=s.record_id,
        category=s.category,
        title=s.title,
        country=s.country,
        industry=s.industry,
        years=s.years,
        fields=s.fields or {},
        text=s.text,
        status=s.status,
        published_at=s.published_at,
        removed_reason=s.removed_reason,
    )
