"""Read-only repository over the S2-CRM objects used by the panel."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.models import Contact, EventRegistration, Interaction, MemberCompany

VALID_INTERACTION_TYPES = ("visit", "call", "meeting")


@dataclass(frozen=True)
class Coverage:
    verified: int
    total: int


class CrmRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def company_index(self, site_id: str) -> dict[str, str]:
        """Map the member company primary key to its business code."""
        stmt = select(MemberCompany.id, MemberCompany.company_code).where(
            MemberCompany.site_id == site_id,
            MemberCompany.deleted_at.is_(None),
            MemberCompany.status == "active",
        )
        return {row[0]: row[1] for row in self._session.execute(stmt)}

    def member_companies(self, site_id: str) -> list[str]:
        stmt = select(MemberCompany.company_code).where(
            MemberCompany.site_id == site_id,
            MemberCompany.deleted_at.is_(None),
            MemberCompany.status == "active",
        )
        return [row[0] for row in self._session.execute(stmt)]

    def contact_coverage(self, site_id: str) -> Coverage:
        base = (
            select(func.count(Contact.id), func.count(Contact.verified_at))
            .join(MemberCompany, MemberCompany.id == Contact.company_id)
            .where(
                Contact.site_id == site_id,
                Contact.deleted_at.is_(None),
                Contact.status == "active",
                MemberCompany.deleted_at.is_(None),
            )
        )
        row = self._session.execute(base).one()
        return Coverage(verified=int(row[1] or 0), total=int(row[0] or 0))

    def offline_companies(self, site_id: str, start: date, end: date) -> set[str]:
        """Companies with at least one qualifying CRM interaction in the window."""
        stmt = (
            select(distinct(MemberCompany.company_code))
            .join(Interaction, Interaction.company_id == MemberCompany.id)
            .where(
                Interaction.site_id == site_id,
                Interaction.deleted_at.is_(None),
                Interaction.occurred_on >= start,
                Interaction.occurred_on <= end,
                Interaction.interaction_type.in_(VALID_INTERACTION_TYPES),
                MemberCompany.deleted_at.is_(None),
            )
        )
        return {row[0] for row in self._session.execute(stmt)}

    def offline_counts(self, site_id: str, start: date, end: date) -> dict[str, int]:
        stmt = (
            select(MemberCompany.company_code, func.count(Interaction.id))
            .join(Interaction, Interaction.company_id == MemberCompany.id)
            .where(
                Interaction.site_id == site_id,
                Interaction.deleted_at.is_(None),
                Interaction.occurred_on >= start,
                Interaction.occurred_on <= end,
                Interaction.interaction_type.in_(VALID_INTERACTION_TYPES),
                MemberCompany.deleted_at.is_(None),
            )
            .group_by(MemberCompany.company_code)
        )
        return {row[0]: int(row[1] or 0) for row in self._session.execute(stmt)}

    def event_attendance(self, site_id: str, start: date, end: date) -> tuple[int, int]:
        attended_flag = case((EventRegistration.attended.is_(True), 1), else_=0)
        stmt = select(
            func.count(EventRegistration.id),
            func.sum(attended_flag),
        ).where(
            EventRegistration.site_id == site_id,
            EventRegistration.deleted_at.is_(None),
            EventRegistration.registered_on >= start,
            EventRegistration.registered_on <= end,
        )
        row = self._session.execute(stmt).one()
        return int(row[0] or 0), int(row[1] or 0)
