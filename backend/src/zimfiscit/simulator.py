from __future__ import annotations

import asyncio

from .worker import FdmsAcknowledgement, SignedReceipt


class FdmsSimulator:
    """Local-only FDMS response simulator; it does not validate device signatures."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._last_global_no: dict[str, int] = {}
        self._acknowledgements: dict[tuple[str, int, bytes], FdmsAcknowledgement] = {}
        self._next_receipt_id = 1

    async def submit(self, signed: SignedReceipt) -> FdmsAcknowledgement:
        invoice_no = str(signed.payload.get("invoice_no", ""))
        if invoice_no.endswith("-TIMEOUT"):
            raise TimeoutError("Simulated FDMS timeout")
        if not signed.receipt_hash or not signed.device_signature:
            raise ValueError("Simulator requires a pre-signed receipt fixture")

        device_id = str(signed.payload.get("device_id", ""))
        global_no = signed.payload.get("receipt_global_no")
        if not device_id or not isinstance(global_no, int):
            raise ValueError("Simulator requires device_id and receipt_global_no")

        async with self._lock:
            key = (device_id, global_no, signed.receipt_hash)
            if key in self._acknowledgements:
                return self._acknowledgements[key]

            last_global_no = self._last_global_no.get(device_id, 0)
            if global_no != last_global_no + 1:
                raise ValueError(
                    "Simulator requires ascending receipt_global_no values"
                )

            errors: tuple[str, ...]
            if invoice_no.endswith("-RED"):
                color, errors = "Red", ("RCPT026",)
            elif invoice_no.endswith("-GREY"):
                color, errors = "Grey", ("SIMULATED_GREY",)
            else:
                color, errors = "Green", ()

            acknowledgement = FdmsAcknowledgement(self._next_receipt_id, color, errors)
            self._next_receipt_id += 1
            self._last_global_no[device_id] = global_no
            self._acknowledgements[key] = acknowledgement
            return acknowledgement
