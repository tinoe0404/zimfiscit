from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from zimfiscit.accounts import AccountLinkError, AccountService
from zimfiscit.models import Account, Base, Business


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


def test_link_creates_a_google_subject_to_business_mapping() -> None:
    sessions, business, _ = _setup()

    linked = AccountService(sessions).link(
        google_subject="google-123",
        business_id=business.id,
    )

    with sessions() as session:
        account = session.scalar(
            select(Account).where(Account.google_subject == "google-123")
        )
    assert account is not None
    assert linked.id == account.id
    assert linked.business_id == business.id


def test_link_is_idempotent_for_the_same_mapping() -> None:
    sessions, business, _ = _setup()
    service = AccountService(sessions)

    first = service.link(google_subject="google-123", business_id=business.id)
    second = service.link(google_subject="google-123", business_id=business.id)

    assert first == second


def test_link_rejects_unknown_business() -> None:
    sessions, _, _ = _setup()

    with pytest.raises(AccountLinkError):
        AccountService(sessions).link(
            google_subject="google-123",
            business_id=uuid4(),
        )


def test_link_rejects_subject_already_linked_to_another_business() -> None:
    sessions, business, other_business = _setup()
    service = AccountService(sessions)
    service.link(google_subject="google-123", business_id=business.id)

    with pytest.raises(AccountLinkError):
        service.link(google_subject="google-123", business_id=other_business.id)


def test_link_rejects_a_second_subject_for_the_same_business() -> None:
    sessions, business, _ = _setup()
    service = AccountService(sessions)
    service.link(google_subject="google-123", business_id=business.id)

    with pytest.raises(AccountLinkError):
        service.link(google_subject="google-456", business_id=business.id)


def test_unlink_removes_the_mapping() -> None:
    sessions, business, _ = _setup()
    service = AccountService(sessions)
    service.link(google_subject="google-123", business_id=business.id)

    assert service.unlink(google_subject="google-123") is True
    assert service.unlink(google_subject="google-123") is False


@pytest.mark.parametrize("subject", ["", "   ", "s" * 256])
def test_link_rejects_invalid_google_subjects(subject: str) -> None:
    sessions, business, _ = _setup()

    with pytest.raises(AccountLinkError):
        AccountService(sessions).link(
            google_subject=subject,
            business_id=business.id,
        )
