"""Seals (or unseals) the protected columns of an existing database (docs/data-protection.md).

Run by the desktop app when the owner turns data protection on, with the API stopped and the owner's
database login, so row-level security does not hide any business. The key comes in the environment
(``SMARTBIZ_DATA_KEY``, URL-safe base64), never on the command line. Safe to run again: values already
in the wanted form are skipped, so a run that was interrupted just continues. Each table is done in one
transaction.

    python -m app.scripts.protect_data seal      # plain values become sealed
    python -m app.scripts.protect_data unseal    # sealed values become plain again (to turn protection off)

"""

import asyncio
import base64
import os
import sys
from collections.abc import Callable

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core import crypto
from app.core.config import get_settings
from app.core.ids import new_id

TABLES: dict[str, tuple[str, ...]] = {
    "employee": (
        "basic_salary",
        "housing_allowance",
        "transport_allowance",
        "other_allowance",
        "person_code",
        "iban",
    ),
    "employee_document": ("number",),
    "payroll_line": (
        "basic",
        "housing",
        "transport",
        "other",
        "additions",
        "unpaid_deduction",
        "advance_recovery",
        "gross",
        "net",
        "gratuity_accrual",
    ),
}


def convert(value: str | None, seal: bool, key: bytes, binding: str) -> str | None:
    """The value in the wanted form, or None when it already is (nothing to write)."""
    if value is None:
        return None
    if seal:
        return None if crypto.is_encrypted(value) else crypto.encrypt_text(value, key, binding)
    return crypto.decrypt_text(value, key, binding) if crypto.is_encrypted(value) else None


async def store_escrow(url: str, wrapped: str, fingerprint: str) -> int:
    """One escrow row per business (the same wrapped key), unless already there. Returns rows added."""
    engine = create_async_engine(url)
    added = 0
    insert_sql = (
        "INSERT INTO key_escrow (id, tenant_id, wrapped_key, fingerprint) "
        "SELECT CAST(:id AS uuid), CAST(:t AS uuid), CAST(:w AS text), CAST(:f AS varchar) WHERE NOT EXISTS "
        "(SELECT 1 FROM key_escrow WHERE tenant_id = :t AND fingerprint = :f)"
    )
    try:
        async with engine.begin() as conn:
            for (tenant_id,) in (await conn.execute(text("SELECT id FROM tenant"))).all():
                done = await conn.execute(
                    text(insert_sql), {"id": new_id(), "t": tenant_id, "w": wrapped, "f": fingerprint}
                )
                added += done.rowcount
    finally:
        await engine.dispose()
    return added


async def run(mode: str, key: bytes, url: str, progress: Callable[[str], None] = print) -> int:
    seal = mode == "seal"
    engine = create_async_engine(url)
    changed = 0
    try:
        for table, columns in TABLES.items():
            async with engine.begin() as conn:
                quoted = ", ".join(f'"{c}"' for c in columns)
                select = f"SELECT id, tenant_id, {quoted} FROM {table}"  # noqa: S608 - names are fixed above
                rows = (await conn.execute(text(select))).all()
                for row in rows:
                    new = {c: convert(row[2 + i], seal, key, str(row[1])) for i, c in enumerate(columns)}
                    new = {c: v for c, v in new.items() if v is not None}
                    if not new:
                        continue
                    assignments = ", ".join(f'"{c}" = :{c}' for c in new)
                    update = f"UPDATE {table} SET {assignments} WHERE id = :id"  # noqa: S608 - names are fixed above
                    await conn.execute(text(update), {**new, "id": row[0]})
                    changed += 1
            progress(f"{table}: done")
    finally:
        await engine.dispose()
    return changed


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in ("seal", "unseal"):
        print("usage: python -m app.scripts.protect_data seal|unseal", file=sys.stderr)
        return 2
    text_key = os.environ.get("SMARTBIZ_DATA_KEY", "")
    key = base64.urlsafe_b64decode(text_key + "=" * (-len(text_key) % 4)) if text_key else b""
    if len(key) != crypto.KEY_BYTES:
        print("SMARTBIZ_DATA_KEY must be a 32-byte key (URL-safe base64)", file=sys.stderr)
        return 2
    url = get_settings().database_url
    changed = asyncio.run(run(argv[0], key, url))
    print(f"{changed} rows changed")
    wrapped = os.environ.get("SMARTBIZ_ESCROW_WRAPPED")
    fingerprint = os.environ.get("SMARTBIZ_ESCROW_FINGERPRINT")
    if argv[0] == "seal" and wrapped and fingerprint:
        print(f"{asyncio.run(store_escrow(url, wrapped, fingerprint))} escrow copies stored")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
