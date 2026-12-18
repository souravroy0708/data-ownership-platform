"""Search over approved (published) summaries only. PostgreSQL full-text search."""

from __future__ import annotations

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.vault import Summary, SummaryStatus
from app.schemas.common import Page
from app.schemas.market import SearchResult


async def search_summaries(
    db: AsyncSession,
    *,
    q: str | None,
    category: str | None,
    country: str | None,
    industry: str | None,
    min_years: int | None,
    exclude_owner_id=None,
    page: int = 1,
    page_size: int = 20,
) -> Page[SearchResult]:
    stmt: Select = (
        select(Summary, User.owner_code)
        .join(User, User.id == Summary.owner_id)
        .where(Summary.status == SummaryStatus.published, User.is_active.is_(True))
    )
    rank = None
    if q and q.strip():
        tsq = func.websearch_to_tsquery("english", q.strip())
        # Full-text match, with a prefix fallback so partial words still find results.
        # % and _ are literal characters here, not wildcards.
        like = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(or_(Summary.search_vector.op("@@")(tsq), Summary.text.ilike(f"%{like}%", escape="\\")))
        rank = func.ts_rank_cd(Summary.search_vector, tsq)
    if category:
        stmt = stmt.where(Summary.category == category)
    if country:
        stmt = stmt.where(Summary.country == country)
    if industry:
        stmt = stmt.where(Summary.industry == industry)
    if min_years:
        stmt = stmt.where(Summary.years >= min_years)
    if exclude_owner_id is not None:
        stmt = stmt.where(Summary.owner_id != exclude_owner_id)

    total = await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    order = [rank.desc(), Summary.published_at.desc()] if rank is not None else [Summary.published_at.desc()]
    rows = (await db.execute(stmt.order_by(*order).limit(page_size).offset((page - 1) * page_size))).all()
    items = [
        SearchResult(
            summary_id=s.id,
            profile_code=code,
            category=s.category,
            title=s.title,
            text=s.text,
            country=s.country,
            industry=s.industry,
            years=s.years,
            published_at=s.published_at,
        )
        for s, code in rows
    ]
    return Page(items=items, total=total, page=page, page_size=page_size)
