from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from zimfiscit.accounts import (
    MAX_FAILED_ATTEMPTS,
    AccountLinkError,
    AccountService,
)
from zimfiscit.models import Account, Base, Business
from zimfiscit.passwords import verify_password

PASSWORD = "correct horse battery staple"
WRONG_PASSWORD = "incorrect horse battery staple"


def _setup() -> tuple[sessionmaker[Session], Business, Business]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        business = Business(name="Example Ltd", tin="1234567890")
        other_business = Business(name="Other Ltd", tin="9876543210")
        session.add_all((business, other_business))
        session.flush()
        business_id = business.id
        other_business_id = other_business.id
    with sessions.begin() as session:
        return (
            sessions,
            session.get(Business, business_id),
            session.get(Business, other_business_id),
        )


def test_create_stores_hashed_password_and_business_mapping() -> None:
    sessions, business, _ = _setup()

    linked = AccountService(sessions).create(
        email="Owner@Example.com",
        password=PASSWORD,
        business_id=business.id,
    )

    with sessions() as session:
        account = session.scalar(
            select(Account).where(Account.email == "owner@example.com")
        )
    assert account is not None
    assert linked.id == account.id
    assert linked.email == "owner@example.com"
    assert linked.business_id == business.id
    assert account.password_hash is not None
    assert account.password_hash != PASSWORD
    assert verify_password(PASSWORD, account.password_hash)


def test_create_rejects_duplicate_email() -> None:
    sessions, business, other_business = _setup()
    service = AccountService(sessions)
    service.create(
        email="owner@example.com", password=PASSWORD, business_id=business.id
    )

    with pytest.raises(AccountLinkError):
        service.create(
            email="owner@example.com",
            password=PASSWORD,
            business_id=other_business.id,
        )


def test_create_rejects_second_account_for_the_same_business() -> None:
    sessions, business, _ = _setup()
    service = AccountService(sessions)
    service.create(
        email="owner@example.com", password=PASSWORD, business_id=business.id
    )

    with pytest.raises(AccountLinkError):
        service.create(
            email="second@example.com",
            password=PASSWORD,
            business_id=business.id,
        )


def test_create_rejects_unknown_business() -> None:
    sessions, _, _ = _setup()

    with pytest.raises(AccountLinkError):
        AccountService(sessions).create(
            email="owner@example.com",
            password=PASSWORD,
            business_id=uuid4(),
        )


@pytest.mark.parametrize(
    "email",
    ["", "   ", "no-at-sign", "@example.com", "owner@localhost", "a" * 321 + "@x.com"],
)
def test_create_rejects_invalid_emails(email: str) -> None:
    sessions, business, _ = _setup()

    with pytest.raises(AccountLinkError):
        AccountService(sessions).create(
            email=email,
            password=PASSWORD,
            business_id=business.id,
        )


def test_create_rejects_short_passwords() -> None:
    sessions, business, _ = _setup()

    with pytest.raises(AccountLinkError):
        AccountService(sessions).create(
            email="owner@example.com",
            password="too-short",
            business_id=business.id,
        )


def test_authenticate_accepts_correct_credentials() -> None:
    sessions, business, _ = _setup()
    service = AccountService(sessions)
    created = service.create(
        email="owner@example.com", password=PASSWORD, business_id=business.id
    )

    authenticated = service.authenticate(email=" OWNER@example.com ", password=PASSWORD)

    assert authenticated == created


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("owner@example.com", WRONG_PASSWORD),
        ("unknown@example.com", PASSWORD),
        ("not-an-email", PASSWORD),
    ],
)
def test_authenticate_rejects_invalid_credentials(email: str, password: str) -> None:
    sessions, business, _ = _setup()
    service = AccountService(sessions)
    service.create(
        email="owner@example.com", password=PASSWORD, business_id=business.id
    )

    assert service.authenticate(email=email, password=password) is None


def test_authenticate_locks_after_repeated_failures() -> None:
    sessions, business, _ = _setup()
    service = AccountService(sessions)
    service.create(
        email="owner@example.com", password=PASSWORD, business_id=business.id
    )

    for _ in range(MAX_FAILED_ATTEMPTS):
        assert (
            service.authenticate(email="owner@example.com", password=WRONG_PASSWORD)
            is None
        )

    assert service.authenticate(email="owner@example.com", password=PASSWORD) is None

    with sessions.begin() as session:
        account = session.scalar(
            select(Account).where(Account.email == "owner@example.com")
        )
        assert account is not None
        account.locked_until = datetime.now(UTC) - timedelta(seconds=1)

    assert (
        service.authenticate(email="owner@example.com", password=PASSWORD) is not None
    )


def test_set_password_replaces_the_hash_and_clears_lockout() -> None:
    sessions, business, _ = _setup()
    service = AccountService(sessions)
    service.create(
        email="owner@example.com", password=PASSWORD, business_id=business.id
    )
    for _ in range(MAX_FAILED_ATTEMPTS):
        service.authenticate(email="owner@example.com", password=WRONG_PASSWORD)

    assert service.set_password(
        email="owner@example.com", password="a new secure password"
    )

    assert (
        service.authenticate(
            email="owner@example.com", password="a new secure password"
        )
        is not None
    )
    assert service.authenticate(email="owner@example.com", password=PASSWORD) is None


def test_delete_removes_the_account() -> None:
    sessions, business, _ = _setup()
    service = AccountService(sessions)
    service.create(
        email="owner@example.com", password=PASSWORD, business_id=business.id
    )

    assert service.delete(email=" OWNER@example.com ") is True
    assert service.delete(email="owner@example.com") is False
