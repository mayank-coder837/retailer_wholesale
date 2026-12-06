"""Providers that carry an e-invoice to the tax authority (P2.9).

The accredited service provider is not chosen yet (open question R26), so what exists is the interface and a
*recording* adapter: it keeps the document as "sent" without leaving the machine. A real provider is one class
here and one setting (``SMARTBIZ_EINVOICE_PROVIDER``); nothing else changes.
"""

import hashlib
from dataclasses import dataclass
from typing import Protocol

from app.core.errors import UnprocessableError


@dataclass(frozen=True)
class AdapterResult:
    status: str  # sent | accepted | rejected
    external_id: str | None = None
    message: str | None = None


class UnknownProviderError(UnprocessableError):
    code = "einvoice_unknown_provider"
    title = "The e-invoice provider named in the settings is not available"


class Adapter(Protocol):
    name: str

    async def submit(self, xml: str, *, number: str) -> AdapterResult: ...


class RecordingAdapter:
    """Keeps the invoice as sent, with a reference made from its content: no network."""

    name = "recording"

    async def submit(self, xml: str, *, number: str) -> AdapterResult:
        digest = hashlib.sha256(xml.encode()).hexdigest()[:16].upper()
        return AdapterResult(
            status="sent", external_id=f"REC-{digest}", message=f"Recorded {number}, not sent"
        )


ADAPTERS: dict[str, Adapter] = {RecordingAdapter.name: RecordingAdapter()}


def get(name: str) -> Adapter:
    try:
        return ADAPTERS[name]
    except KeyError:
        raise UnknownProviderError(provider=name) from None
