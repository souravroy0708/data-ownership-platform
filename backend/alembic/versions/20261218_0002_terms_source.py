"""Record who proposed the current terms (agent or owner)

Revision ID: 0002_terms_source
Revises: b87c05c87e50
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_terms_source"
down_revision: str | None = "b87c05c87e50"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("access_requests", sa.Column("terms_source", sa.String(length=16), nullable=True))
    # Existing terms came from whoever last proposed them: the agent or the owner (counter-offer).
    # System messages ("accepted", "approved") repeat the terms, so they don't count.
    op.execute(
        """
        UPDATE access_requests r SET terms_source = (
            SELECT m.sender FROM negotiation_messages m
            WHERE m.request_id = r.id AND m.proposal IS NOT NULL AND m.sender IN ('agent', 'owner')
            ORDER BY m.created_at DESC LIMIT 1
        )
        WHERE r.terms_price IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_column("access_requests", "terms_source")
