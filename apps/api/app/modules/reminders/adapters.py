"""Messaging providers (P2.11): WhatsApp Business and e-mail.

No provider account exists yet (open question R27), so the interface has one *recording* adapter: the
message is
kept as "sent" without leaving the machine. A real provider is one class here and one setting
(``SMARTBIZ_MESSAGING_PROVIDER``); the reminder logic does not change.
"""

import hashlib
from dataclasses import dataclass
from typing import Protocol

from app.core.errors import UnprocessableError


@dataclass(frozen=True)
class SendResult:
    ok: bool
    external_id: str | None = None
    detail: str | None = None


class UnknownMessagingProviderError(UnprocessableError):
    code = "messaging_unknown_provider"
    title = "The messaging provider named in the settings is not available"


class Messenger(Protocol):
    name: str

    async def send(self, channel: str, recipient: str, body: str) -> SendResult: ...


class RecordingMessenger:
    name = "recording"

    async def send(self, channel: str, recipient: str, body: str) -> SendResult:
        digest = hashlib.sha256(f"{channel}|{recipient}|{body}".encode()).hexdigest()[:16].upper()
        return SendResult(ok=True, external_id=f"REC-{digest}", detail="Recorded, not sent")


MESSENGERS: dict[str, Messenger] = {RecordingMessenger.name: RecordingMessenger()}


def get(name: str) -> Messenger:
    try:
        return MESSENGERS[name]
    except KeyError:
        raise UnknownMessagingProviderError(provider=name) from None
