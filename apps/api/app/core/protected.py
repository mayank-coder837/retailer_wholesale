"""Column types that keep a value encrypted in the database and plain in the program (docs/data-
protection.md).

``ProtectedText`` and ``ProtectedDecimal`` are text columns. When the business has a data key the value
is sealed on the way in and opened on the way out, so the rest of the code never sees ciphertext; with
no key the value is stored as plain text (so a database from before protection still works, and a column
can hold both while it is being converted). A value that is sealed but whose key this machine lacks
raises ``ProtectedDataLockedError``: better a clear refusal than a wrong number in a payroll.

Searching or summing in SQL cannot see inside, so these are used only for values that are read and
written through the program, never filtered or added up by the database.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import Text
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

from app.core import crypto
from app.core.keyring import ProtectedDataLockedError, current_tenant, keyring

FOUR_PLACES = Decimal("0.0001")


def _seal(text: str) -> str:
    tenant = current_tenant.get()
    key = keyring.key_for(tenant)
    return text if key is None else crypto.encrypt_text(text, key, str(tenant))


def _open(value: str) -> str:
    if not crypto.is_encrypted(value):
        return value
    tenant = current_tenant.get()
    key = keyring.key_for(tenant)
    if key is None:
        raise ProtectedDataLockedError()
    try:
        return crypto.decrypt_text(value, key, str(tenant))
    except crypto.DecryptionError as error:
        raise ProtectedDataLockedError() from error


class ProtectedText(TypeDecorator[str]):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        return None if value is None else _seal(value)

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        return None if value is None else _open(value)


class ProtectedDecimal(TypeDecorator[Decimal]):
    """An amount with four decimals, kept as text (sealed when there is a key)."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Dialect) -> str | None:
        if value is None:
            return None
        amount = Decimal(value).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)
        return _seal(format(amount, "f"))

    def process_result_value(self, value: str | None, dialect: Dialect) -> Decimal | None:
        return None if value is None else Decimal(_open(value)).quantize(FOUR_PLACES)


PROTECTED_TYPES = (ProtectedText, ProtectedDecimal)
