"""Panel schema: S2-CRM objects, S3-TRK daily aggregates and the raw event table.

Revision ID: 0001_panel_schema
Revises:
Create Date: 2026-11-28
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_panel_schema"
down_revision = None
branch_labels = None
depends_on = None

TABLES = (
    "mem_site",
    "s2_crm_member_company",
    "s2_crm_contact",
    "s2_crm_interaction",
    "s2_crm_event",
    "s2_crm_event_registration",
    "trk_daily_summary",
    "trk_page_daily",
    "trk_hall_daily",
    "s3_trk_event_raw",
)


def upgrade() -> None:
    bind = op.get_bind()
    from app.models import Base

    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    for name in reversed(TABLES):
        bind.execute(sa.text("DROP TABLE IF EXISTS " + name))
