import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.api_keys import ApiKeyScope, ApiKeyService
from zimfiscit.models import ApiKey, Base, Business, Device


def _setup() -> tuple[sessionmaker[Session], Business, Device, Business]:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        business = Business(name="Example", tin="1234567890")
        other_business = Business(name="Other", tin="9876543210")
        session.add_all((business, other_business))
        session.flush()
        device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=321,
            serial_no="SN-1",
            model_name="Model",
            model_version="1",
            status="active",
        )
        session.add(device)
        session.flush()
        return sessions, business, device, other_business


def test_issued_key_is_hashed_and_authentication_tracks_use() -> None:
    sessions, business, _, _ = _setup()
    service = ApiKeyService(sessions)

    issued = service.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    principal = service.authenticate(issued.token)

    assert principal is not None
    assert principal.business_id == business.id
    assert principal.device_id is None
    with sessions() as session:
        stored = session.scalar(select(ApiKey))
        assert stored is not None
        assert stored.key_hash != issued.token
        assert stored.last_used_at is not None


def test_invalid_and_revoked_keys_do_not_authenticate() -> None:
    sessions, business, _, other_business = _setup()
    service = ApiKeyService(sessions)
    issued = service.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    replacement = "A" if issued.token[-1] != "A" else "B"
    tampered = issued.token[:-1] + replacement

    assert service.authenticate("invalid") is None
    assert service.authenticate(tampered) is None
    assert (
        service.revoke(
            business_id=other_business.id,
            api_key_id=issued.id,
        )
        is False
    )
    assert (
        service.revoke(
            business_id=business.id,
            api_key_id=issued.id,
        )
        is True
    )
    assert service.authenticate(issued.token) is None


def test_device_scoped_key_requires_a_device_owned_by_the_business() -> None:
    sessions, business, device, other_business = _setup()
    service = ApiKeyService(sessions)

    with pytest.raises(ValueError, match="require a device"):
        service.issue(
            business_id=business.id,
            name="POS",
            scope=ApiKeyScope.DEVICE,
        )
    with pytest.raises(ValueError, match="not available"):
        service.issue(
            business_id=other_business.id,
            name="POS",
            scope=ApiKeyScope.DEVICE,
            device_id=device.id,
        )

    issued = service.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    principal = service.authenticate(issued.token)
    assert principal is not None
    assert principal.device_id == device.id


def test_business_key_cannot_receive_a_device_restriction() -> None:
    sessions, business, device, _ = _setup()
    with pytest.raises(ValueError, match="cannot be restricted"):
        ApiKeyService(sessions).issue(
            business_id=business.id,
            name="ERP",
            scope=ApiKeyScope.BUSINESS,
            device_id=device.id,
        )


def test_list_returns_business_keys_without_exposing_secret() -> None:
    sessions, business, device, other_business = _setup()
    service = ApiKeyService(sessions)
    service.issue(business_id=business.id, name="ERP", scope=ApiKeyScope.BUSINESS)
    service.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    service.issue(
        business_id=other_business.id,
        name="Other",
        scope=ApiKeyScope.BUSINESS,
    )

    records = service.list(business_id=business.id)

    assert [record.name for record in records] == ["POS", "ERP"]
    assert all(record.business_id == business.id for record in records)
    assert records[0].device_id == device.id
    assert records[1].device_id is None
    assert all(not hasattr(record, "token") for record in records)
    assert all(not hasattr(record, "key_hash") for record in records)
