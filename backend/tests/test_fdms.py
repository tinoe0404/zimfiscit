import asyncio

import httpx
import pytest

from zimfiscit.fdms import (
    FdmsClient,
    FdmsConfig,
    FdmsError,
    FdmsOperation,
)


def test_fdms_verify_taxpayer_sends_required_headers_without_client_cert() -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            assert request.method == "POST"
            assert request.url.path == "/verifyTaxpayerInformation"
            assert request.headers["DeviceModelName"] == "TestModel"
            assert request.headers["DeviceModelVersionNo"] == "1.0"
            assert await request.aread() == (
                b'{"deviceID":321,"activationKey":"AB12CD34","deviceSerialNo":"SN-001"}'
            )
            return httpx.Response(
                200,
                json={
                    "operationID": "op-1",
                    "taxPayerName": "Example",
                    "taxPayerTIN": "1234567890",
                },
            )

        transport = httpx.MockTransport(handler)
        client = FdmsClient(
            config=FdmsConfig(
                base_url="https://fdms.example",
                model_name="TestModel",
                model_version="1.0",
            ),
            enabled=True,
            operation_paths={
                FdmsOperation.VERIFY_TAXPAYER: "/verifyTaxpayerInformation",
            },
            transport=transport,
        )
        try:
            result = await client.verify_taxpayer(
                device_id=321,
                activation_key="AB12CD34",
                serial_no="SN-001",
            )
            assert result["operationID"] == "op-1"
        finally:
            await client.close()

    asyncio.run(run())


def test_fdms_maps_problem_details_to_typed_error() -> None:
    async def run() -> None:
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                422,
                json={
                    "code": "DEV02",
                    "detail": "Activation key is incorrect.",
                },
                headers={"content-type": "application/problem+json"},
            )

        client = FdmsClient(
            config=FdmsConfig(
                base_url="https://fdms.example",
                model_name="TestModel",
                model_version="1.0",
            ),
            enabled=True,
            operation_paths={
                FdmsOperation.VERIFY_TAXPAYER: "/verifyTaxpayerInformation",
            },
            transport=httpx.MockTransport(handler),
        )
        try:
            with pytest.raises(FdmsError) as raised:
                await client.verify_taxpayer(
                    device_id=321,
                    activation_key="wrong",
                    serial_no="SN-001",
                )
            assert raised.value.status_code == 422
            assert raised.value.code == "DEV02"
            assert raised.value.operation is FdmsOperation.VERIFY_TAXPAYER
        finally:
            await client.close()

    asyncio.run(run())


def test_fdms_requires_configured_operation_path() -> None:
    async def run() -> None:
        client = FdmsClient(
            config=FdmsConfig(
                base_url="https://fdms.example",
                model_name="TestModel",
                model_version="1.0",
            ),
            enabled=True,
            operation_paths={},
        )
        try:
            with pytest.raises(FdmsError, match="No HTTP path"):
                await client.get_status(device_id=321)
        finally:
            await client.close()

    asyncio.run(run())


@pytest.mark.parametrize(
    ("status_code", "retryable"),
    [(422, False), (429, True), (503, True)],
)
def test_fdms_error_retry_classification(status_code: int, retryable: bool) -> None:
    error = FdmsError(
        status_code=status_code,
        code=f"FDMS_HTTP_{status_code}",
        detail="FDMS response",
        operation=FdmsOperation.SUBMIT_RECEIPT,
    )

    assert error.retryable is retryable
