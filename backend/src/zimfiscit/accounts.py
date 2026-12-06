from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.models import Account, Business


class AccountLinkError(ValueError):
    pass


@dataclass(frozen=True)
class LinkedAccount:
    id: UUID
    google_subject: str
    business_id: UUID


class AccountService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def link(
        self,
        *,
        google_subject: str,
        business_id: UUID,
    ) -> LinkedAccount:
        subject = google_subject.strip()
        if not subject or len(subject) > 255:
            raise AccountLinkError("Google subject must contain 1 to 255 characters.")

        with self._sessions.begin() as session:
            if session.get(Business, business_id) is None:
                raise AccountLinkError("Business not found.")

            existing = session.scalar(
                select(Account).where(Account.google_subject == subject)
            )
            if existing is not None:
                if existing.business_id != business_id:
                    raise AccountLinkError(
                        "Google subject is already linked to another business."
                    )
                return LinkedAccount(
                    id=existing.id,
                    google_subject=existing.google_subject,
                    business_id=existing.business_id,
                )

            linked_business = session.scalar(
                select(Account).where(Account.business_id == business_id)
            )
            if linked_business is not None:
                raise AccountLinkError(
                    "Business is already linked to another Google subject."
                )

            account = Account(google_subject=subject, business_id=business_id)
            session.add(account)
            try:
                session.flush()
            except IntegrityError as error:
                raise AccountLinkError(
                    "The account mapping conflicts with an existing link."
                ) from error
            return LinkedAccount(
                id=account.id,
                google_subject=account.google_subject,
                business_id=account.business_id,
            )

    def unlink(self, *, google_subject: str) -> bool:
        subject = google_subject.strip()
        if not subject or len(subject) > 255:
            raise AccountLinkError("Google subject must contain 1 to 255 characters.")

        with self._sessions.begin() as session:
            account = session.scalar(
                select(Account).where(Account.google_subject == subject)
            )
            if account is None:
                return False
            session.delete(account)
            return True
