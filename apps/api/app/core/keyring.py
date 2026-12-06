"""The keys that protect stored data, and whose data is being handled right now (docs/data-protection.md).

A *data key* is 32 random bytes. A main PC has one for the whole installation (``data_key``); a cloud node may
give each business its own (``data_keys``). It lives in the machine's protected secrets file (written by
the desktop app, Windows DPAPI) or, on a cloud node, in its settings; this API only reads it. There is
also one *backup key* for the backup files of this machine (the first business's key). With no key for a
business its protected fields are stored as plain text exactly as before, so protection can be turned on
later and old rows are converted afterwards.

Which business a database value belongs to is not known to the column type, so the request's business is
held in a context variable that ``apply_context`` sets when it scopes the transaction to a tenant.
"""

import base64
import uuid
from contextvars import ContextVar

from app.core.errors import DomainError

current_tenant: ContextVar[uuid.UUID | None] = ContextVar("current_tenant", default=None)


class ProtectedDataLockedError(DomainError):
    code = "protected_data_locked"
    status = 423  # type: ignore[assignment]  # Locked
    title = "This information is protected and this PC does not have the recovery key"


def _decode(text: str) -> bytes:
    raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    if len(raw) != 32:
        raise ValueError("a key is 32 bytes")
    return raw


class Keyring:
    def __init__(self) -> None:
        self.data_keys: dict[uuid.UUID, bytes] = {}
        self.shared_key: bytes | None = None
        self.backup_key: bytes | None = None

    def load(self, data_keys: dict[str, str], shared_key: str | None, backup_key: str | None) -> None:
        self.data_keys = {uuid.UUID(t): _decode(k) for t, k in data_keys.items()}
        self.shared_key = _decode(shared_key) if shared_key else None
        self.backup_key = _decode(backup_key) if backup_key else self.shared_key

    def install(self, tenant_id: uuid.UUID, key: bytes) -> None:
        """Adds (or replaces) a business's key at run time: a test, or the owner entering a recovery key."""
        self.data_keys[tenant_id] = key
        if self.backup_key is None:
            self.backup_key = key

    def remove(self, tenant_id: uuid.UUID) -> None:
        self.data_keys.pop(tenant_id, None)

    def key_for(self, tenant_id: uuid.UUID | None) -> bytes | None:
        if tenant_id is None:
            return None
        return self.data_keys.get(tenant_id) or self.shared_key

    @property
    def enabled(self) -> bool:
        return self.shared_key is not None or bool(self.data_keys)


keyring = Keyring()


def encode_key(key: bytes) -> str:
    return base64.urlsafe_b64encode(key).decode("ascii").rstrip("=")
