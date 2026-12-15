from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.models import Account, Business
from zimfiscit.passwords import (
    PasswordHashError,
    hash_password,
    verify_dummy_password,
    verify_password,
)

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_DURATION = timedelta(minutes=15)


class AccountLinkError(ValueError):
    pass


class AccountConflictError(AccountLinkError):
    pass


@dataclass(frozen=True)
class LinkedAccount:
    id: UUID
    email: str
    name: str | None
    business_id: UUID


def _normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if not normalized or len(normalized) > 320 or "@" not in normalized:
        raise AccountLinkError("A valid email address is required.")

    local_part, _, domain = normalized.partition("@")
    if (
        not local_part
        or not domain
        or "." not in domain
        or any(character.isspace() for character in normalized)
    ):
        raise AccountLinkError("A valid email address is required.")
    return normalized


def _hashed_password(password: str) -> str:
    try:
        return hash_password(password)
    except PasswordHashError as error:
        raise AccountLinkError(str(error)) from error


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class AccountService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def create(
        self,
        *,
        email: str,
        password: str,
        business_id: UUID,
        name: str | None = None,
    ) -> LinkedAccount:
        normalized = _normalize_email(email)
        password_hash = _hashed_password(password)
        display_name = name.strip() if name else None
        if display_name == "":
            display_name = None

        with self._sessions.begin() as session:
            if session.get(Business, business_id) is None:
                raise AccountLinkError("Business not found.")

            existing = session.scalar(
                select(Account).where(Account.email == normalized)
            )
            if existing is not None:
                raise AccountLinkError(
                    "An account with this email address already exists."
                )

            linked_business = session.scalar(
                select(Account).where(Account.business_id == business_id)
            )
            if linked_business is not None:
                raise AccountLinkError("Business is already linked to another account.")

            account = Account(
                email=normalized,
                password_hash=password_hash,
                name=display_name,
                business_id=business_id,
            )
            session.add(account)
            try:
                session.flush()
            except IntegrityError as error:
                raise AccountLinkError(
                    "The account conflicts with an existing record."
                ) from error
            return LinkedAccount(
                id=account.id,
                email=account.email,
                name=account.name,
                business_id=account.business_id,
            )

    def signup_with_business(
        self,
        *,
        email: str,
        password: str,
        business_name: str,
        tin: str,
        name: str | None = None,
        vat_number: str | None = None,
    ) -> LinkedAccount:
        normalized = _normalize_email(email)
        password_hash = _hashed_password(password)
        display_name = name.strip() if name else None
        if display_name == "":
            display_name = None

        clean_business = business_name.strip()
        if not clean_business or len(clean_business) > 200:
            raise AccountLinkError("Business name is required (1-200 characters).")

        clean_tin = tin.strip()
        if len(clean_tin) != 10 or not clean_tin.isdigit():
            raise AccountLinkError("TIN must be exactly 10 digits.")

        clean_vat: str | None = vat_number.strip() if vat_number else None
        if clean_vat == "":
            clean_vat = None
        if clean_vat is not None and (len(clean_vat) != 9 or not clean_vat.isdigit()):
            raise AccountLinkError("VAT number must be 9 digits when provided.")

        with self._sessions.begin() as session:
            if (
                session.scalar(select(Account).where(Account.email == normalized))
                is not None
            ):
                raise AccountConflictError(
                    "An account with this email address already exists."
                )
            if (
                session.scalar(select(Business).where(Business.tin == clean_tin))
                is not None
            ):
                raise AccountConflictError(
                    "A business with this TIN is already registered."
                )

            business = Business(
                name=clean_business,
                tin=clean_tin,
                vat_number=clean_vat,
            )
            session.add(business)
            try:
                session.flush()
            except IntegrityError as error:
                raise AccountConflictError(
                    "A business with this TIN is already registered."
                ) from error

            account = Account(
                email=normalized,
                password_hash=password_hash,
                name=display_name,
                business_id=business.id,
            )
            session.add(account)
            try:
                session.flush()
            except IntegrityError as error:
                raise AccountConflictError(
                    "The account conflicts with an existing record."
                ) from error

            return LinkedAccount(
                id=account.id,
                email=account.email,
                name=account.name,
                business_id=account.business_id,
            )

    def set_password(self, *, email: str, password: str) -> bool:
        normalized = _normalize_email(email)
        password_hash = _hashed_password(password)
        with self._sessions.begin() as session:
            account = session.scalar(select(Account).where(Account.email == normalized))
            if account is None:
                return False
            account.password_hash = password_hash
            account.failed_login_attempts = 0
            account.locked_until = None
            return True

    def delete(self, *, email: str) -> bool:
        normalized = _normalize_email(email)
        with self._sessions.begin() as session:
            account = session.scalar(select(Account).where(Account.email == normalized))
            if account is None:
                return False
            session.delete(account)
            return True

    def authenticate(self, *, email: str, password: str) -> LinkedAccount | None:
        try:
            normalized = _normalize_email(email)
        except AccountLinkError:
            verify_dummy_password(password)
            return None

        with self._sessions.begin() as session:
            account = session.scalar(select(Account).where(Account.email == normalized))
            now = datetime.now(UTC)
            if account is None or account.password_hash is None:
                verify_dummy_password(password)
                return None

            if account.locked_until is not None:
                if _as_utc(account.locked_until) > now:
                    return None
                account.locked_until = None
                account.failed_login_attempts = 0

            if not verify_password(password, account.password_hash):
                account.failed_login_attempts += 1
                if account.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
                    account.failed_login_attempts = 0
                    account.locked_until = now + LOCKOUT_DURATION
                return None

            account.failed_login_attempts = 0
            account.locked_until = None
            return LinkedAccount(
                id=account.id,
                email=account.email,
                name=account.name,
                business_id=account.business_id,
            )
