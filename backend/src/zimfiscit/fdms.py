from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import httpx


class FdmsOperation(StrEnum):
    VERIFY_TAXPAYER = "verifyTaxpayerInformation"
    REGISTER_DEVICE = "registerDevice"
    ISSUE_CERTIFICATE = "issueCertificate"
    GET_CONFIG = "getConfig"
    GET_STATUS = "getStatus"
    OPEN_DAY = "openDay"
    SUBMIT_RECEIPT = "submitReceipt"
    CLOSE_DAY = "closeDay"
    GET_SERVER_CERTIFICATE = "getServerCertificate"
    PING = "ping"


@dataclass(frozen=True)
class FdmsConfig:
    base_url: str
    model_name: str
    model_version: str
    timeout_seconds: float = 30.0
    client_cert: str | None = None
    client_key: str | None = None

    def __post_init__(self) -> None:
        if not self.model_name or not self.model_version:
            raise ValueError("FDMS model name and version are required")
        if self.timeout_seconds <= 0:
            raise ValueError("FDMS timeout must be positive")


class FdmsError(Exception):
    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        detail: str,
        operation: FdmsOperation,
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.operation = operation

    @property
    def retryable(self) -> bool:
        return self.status_code in {429, 500, 502, 503, 504}


class FdmsDisabledError(FdmsError):
    def __init__(self, operation: FdmsOperation) -> None:
        super().__init__(
            status_code=503,
            code="FDMS_DISABLED",
            detail="FDMS calls are disabled.",
            operation=operation,
        )


class FdmsClient:
    def __init__(
        self,
        *,
        config: FdmsConfig,
        enabled: bool,
        operation_paths: Mapping[FdmsOperation, str],
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not enabled:
            raise FdmsDisabledError(FdmsOperation.PING)

        cert: str | tuple[str, str] | None = None
        if config.client_cert and config.client_key:
            cert = (config.client_cert, config.client_key)
        elif config.client_cert:
            cert = config.client_cert

        self._enabled = enabled
        self._config = config
        self._operation_paths = dict(operation_paths)
        self._client = httpx.AsyncClient(
            base_url=config.base_url.rstrip("/") + "/",
            timeout=config.timeout_seconds,
            cert=cert,
            transport=transport,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def call(
        self,
        operation: FdmsOperation,
        payload: Mapping[str, Any],
        *,
        client_certificate_required: bool = True,
    ) -> dict[str, Any]:
        if not self._enabled:
            raise FdmsDisabledError(operation)

        path = self._operation_paths.get(operation)
        if not path:
            raise FdmsError(
                status_code=500,
                code="FDMS_PATH_NOT_CONFIGURED",
                detail=f"No HTTP path is configured for {operation.value}.",
                operation=operation,
            )
        if client_certificate_required and not (
            self._config.client_cert and self._config.client_key
        ):
            raise FdmsError(
                status_code=503,
                code="FDMS_CLIENT_CERTIFICATE_REQUIRED",
                detail="An FDMS client certificate is required for this operation.",
                operation=operation,
            )

        try:
            response = await self._client.post(
                path.lstrip("/"),
                json=dict(payload),
                headers={
                    "DeviceModelName": self._config.model_name,
                    "DeviceModelVersionNo": self._config.model_version,
                },
            )
        except httpx.TimeoutException as error:
            raise FdmsError(
                status_code=504,
                code="FDMS_TIMEOUT",
                detail="The FDMS request timed out.",
                operation=operation,
            ) from error
        except httpx.RequestError as error:
            raise FdmsError(
                status_code=502,
                code="FDMS_UNAVAILABLE",
                detail="The FDMS request could not be completed.",
                operation=operation,
            ) from error

        if not response.is_success:
            body: dict[str, Any] = {}
            if response.headers.get("content-type", "").startswith(
                "application/json"
            ) or response.headers.get("content-type", "").startswith(
                "application/problem+json"
            ):
                try:
                    parsed = response.json()
                except ValueError:
                    parsed = None
                if isinstance(parsed, dict):
                    body = parsed
            code = (
                body.get("code")
                or body.get("title")
                or f"FDMS_HTTP_{response.status_code}"
            )
            detail = body.get("detail") or "FDMS rejected the request."
            raise FdmsError(
                status_code=response.status_code,
                code=str(code),
                detail=str(detail),
                operation=operation,
            )

        body = response.json()
        if not isinstance(body, dict):
            raise FdmsError(
                status_code=502,
                code="FDMS_INVALID_RESPONSE",
                detail="FDMS returned a JSON response without an object.",
                operation=operation,
            )
        return body

    async def verify_taxpayer(
        self, *, device_id: int, activation_key: str, serial_no: str
    ) -> dict[str, Any]:
        return await self.call(
            FdmsOperation.VERIFY_TAXPAYER,
            {
                "deviceID": device_id,
                "activationKey": activation_key,
                "deviceSerialNo": serial_no,
            },
            client_certificate_required=False,
        )

    async def register_device(
        self,
        *,
        device_id: int,
        activation_key: str,
        certificate_request: str,
    ) -> dict[str, Any]:
        return await self.call(
            FdmsOperation.REGISTER_DEVICE,
            {
                "deviceID": device_id,
                "activationKey": activation_key,
                "certificateRequest": certificate_request,
            },
            client_certificate_required=False,
        )

    async def get_config(self, *, device_id: int) -> dict[str, Any]:
        return await self.call(
            FdmsOperation.GET_CONFIG,
            {"deviceID": device_id},
        )

    async def get_status(self, *, device_id: int) -> dict[str, Any]:
        return await self.call(
            FdmsOperation.GET_STATUS,
            {"deviceID": device_id},
        )

    async def ping(self, *, device_id: int) -> dict[str, Any]:
        return await self.call(
            FdmsOperation.PING,
            {"deviceID": device_id},
        )

    async def open_day(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return await self.call(FdmsOperation.OPEN_DAY, payload)

    async def close_day(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return await self.call(FdmsOperation.CLOSE_DAY, payload)

    async def submit_receipt(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        return await self.call(FdmsOperation.SUBMIT_RECEIPT, payload)
