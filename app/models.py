"""Declarative schema for the panel: S3-TRK daily summaries plus S2-CRM objects.

Every business table carries the platform-wide columns (UUID id, org_id, site_id,
created_at, created_by, updated_at, deleted_at) so the aggregator can honour the
soft-delete rule uniformly. The raw event table is declared here only so that the
guard test can prove it exists while never being read by the aggregator.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _uuid() -> str:
    return str(uuid.uuid4())


class AuditMixin:
    """The platform-wide audit columns shared by every business table."""

    org_id: Mapped[str] = mapped_column(String(36), nullable=False, default="org-demo")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Site(AuditMixin, Base):
    __tablename__ = "mem_site"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)


class MemberCompany(AuditMixin, Base):
    """Member enterprise of one site (S2-CRM, read only for this panel)."""

    __tablename__ = "s2_crm_member_company"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    company_code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")


class Contact(AuditMixin, Base):
    """Contact person bound to a member enterprise."""

    __tablename__ = "s2_crm_contact"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    company_id: Mapped[str] = mapped_column(String(36), ForeignKey("s2_crm_member_company.id"), nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")


class Interaction(AuditMixin, Base):
    """S2-CRM interaction record. Only visit/call/meeting count as valid contact."""

    __tablename__ = "s2_crm_interaction"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    company_id: Mapped[str] = mapped_column(String(36), nullable=False)
    interaction_type: Mapped[str] = mapped_column(String(16), nullable=False)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    __table_args__ = (Index("ix_crm_interaction_site_day", "site_id", "occurred_on", "interaction_type"),)


class Event(AuditMixin, Base):
    __tablename__ = "s2_crm_event"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    held_on: Mapped[date] = mapped_column(Date, nullable=False)


class EventRegistration(AuditMixin, Base):
    __tablename__ = "s2_crm_event_registration"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    event_id: Mapped[str] = mapped_column(String(36), ForeignKey("s2_crm_event.id"), nullable=False)
    contact_id: Mapped[str] = mapped_column(String(36), nullable=False)
    registered_on: Mapped[date] = mapped_column(Date, nullable=False)
    attended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class TrkDailySummary(Base):
    """S3-TRK daily aggregation, one row per site/company/day.

    active_contacts is the number of distinct contacts of that company that had at
    least one mini-program event on that day; mini_events is the raw event count of
    the same day, already rolled up upstream.
    """

    __tablename__ = "trk_daily_summary"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    company_id: Mapped[str] = mapped_column(String(36), nullable=False)
    stat_date: Mapped[date] = mapped_column(Date, nullable=False)
    active_contacts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mini_events: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    __table_args__ = (Index("ix_trk_daily_site_date", "site_id", "stat_date"),)


class TrkPageDaily(Base):
    """S3-TRK page-level daily aggregation behind the top-pages block."""

    __tablename__ = "trk_page_daily"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    route: Mapped[str] = mapped_column(String(160), nullable=False)
    stat_date: Mapped[date] = mapped_column(Date, nullable=False)
    pv: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    uv: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    __table_args__ = (Index("ix_trk_page_site_day", "site_id", "stat_date"),)


class TrkHallDaily(Base):
    """S3-TRK daily aggregation of the resource hall funnel."""

    __tablename__ = "trk_hall_daily"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    stat_date: Mapped[date] = mapped_column(Date, nullable=False)
    exposure: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conversion: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class RawEvent(Base):
    """The raw event table of S3-TRK. Declared, seeded, never queried."""

    __tablename__ = "s3_trk_event_raw"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False)
    contact_id: Mapped[str] = mapped_column(String(36), nullable=False)
    route: Mapped[str] = mapped_column(String(160), nullable=False)
    event_name: Mapped[str] = mapped_column(String(48), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=func.now())
