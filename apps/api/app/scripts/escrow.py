"""The platform administrator's tools for the escrow copy of a lost recovery key.

    python -m app.scripts.escrow keygen --out escrow-private.pem   # once, on an offline PC
    python -m app.scripts.escrow list                                # waiting requests, all businesses
    python -m app.scripts.escrow release REQUEST_ID --private-key escrow-private.pem --verified "NOTE"

``list`` and ``release`` use the database login in ``SMARTBIZ_DATABASE_URL`` (the owner login, so they see
every business). ``release`` is the administrator check: it refuses unless the request is still waiting, the
waiting period has passed, an identity note is given, and the private key is the one the data key was wrapped
for. Then it prints the recovery key once, marks the request released and writes an audit row. It never writes
the key to disk. See docs/data-protection.md.
"""

import argparse
import asyncio
import sys
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import insert, text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.core import crypto
from app.core.config import get_settings
from app.core.platform_models import AuditLog


class ReleaseRefusedError(Exception):
    """The request cannot be released; the message says why, in plain words."""


async def release(
    conn: AsyncConnection, request_id: uuid.UUID, private_pem: bytes, identity_note: str, now: datetime
) -> str:
    """Checks everything, marks the request released and returns the recovery key text."""
    if len(identity_note.strip()) < 10:
        raise ReleaseRefusedError("Say how the owner's identity was verified (at least a short sentence).")
    row = (
        await conn.execute(
            text(
                "SELECT tenant_id, status, release_after FROM key_recovery_request WHERE id = :id FOR UPDATE"
            ),
            {"id": request_id},
        )
    ).one_or_none()
    if row is None:
        raise ReleaseRefusedError("No such request.")
    tenant_id, status, release_after = row
    if status != "pending":
        raise ReleaseRefusedError(f"The request is {status}, not waiting.")
    if now < release_after:
        raise ReleaseRefusedError(f"The waiting period ends at {release_after:%Y-%m-%d %H:%M} UTC.")
    escrow = (
        await conn.execute(
            text(
                "SELECT wrapped_key, fingerprint FROM key_escrow "
                "WHERE tenant_id = :t ORDER BY created_at DESC"
            ),
            {"t": tenant_id},
        )
    ).first()
    if escrow is None:
        raise ReleaseRefusedError("There is no escrow copy of the key for this business.")
    try:
        key = crypto.unwrap_from_escrow(escrow[0], private_pem)
    except crypto.DecryptionError as error:
        message = f"That private key does not match this escrow copy ({escrow[1][:12]}...)."
        raise ReleaseRefusedError(message) from error
    note = identity_note.strip()
    await conn.execute(
        text(
            "UPDATE key_recovery_request SET status = 'released', released_at = :now, identity_note = :note "
            "WHERE id = :id"
        ),
        {"now": now, "note": note[:500], "id": request_id},
    )
    await conn.execute(
        insert(AuditLog).values(
            tenant_id=tenant_id,
            action="override",
            entity_type="key_recovery_request",
            entity_id=request_id,
            client="cli",
            reason=f"recovery key released: {note}"[:500],
        )
    )
    return crypto.recovery_key(key)


async def waiting(conn: AsyncConnection) -> list[tuple[str, ...]]:
    rows = await conn.execute(
        text(
            "SELECT r.id, t.name, r.created_at, r.release_after, r.reason FROM key_recovery_request r "
            "JOIN tenant t ON t.id = r.tenant_id WHERE r.status = 'pending' ORDER BY r.created_at"
        )
    )
    return [tuple(str(v) for v in row) for row in rows]


async def _with_db[T](action: Callable[[AsyncConnection], Awaitable[T]]) -> T:
    engine = create_async_engine(get_settings().database_url)
    try:
        async with engine.begin() as conn:
            return await action(conn)
    finally:
        await engine.dispose()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="escrow")
    sub = parser.add_subparsers(dest="command", required=True)
    keygen = sub.add_parser("keygen")
    keygen.add_argument("--out", type=Path, required=True)
    sub.add_parser("list")
    rel = sub.add_parser("release")
    rel.add_argument("request_id", type=uuid.UUID)
    rel.add_argument("--private-key", type=Path, required=True)
    rel.add_argument("--verified", required=True)
    args = parser.parse_args(argv)

    if args.command == "keygen":
        if args.out.exists():
            print(f"{args.out} exists; not overwriting.", file=sys.stderr)
            return 2
        private_pem, public_pem = crypto.make_escrow_keypair()
        args.out.write_bytes(private_pem)
        print(
            f"Private key written to {args.out}. Keep it OFFLINE (two copies, two places). Never commit it."
        )
        print(f"Fingerprint: {crypto.escrow_fingerprint(public_pem)}")
        print("Public key (put it in packages/config/product.json as escrowPublicKey):")
        print(public_pem.decode("ascii"))
        return 0
    if args.command == "list":
        for row in asyncio.run(_with_db(waiting)):
            print("  ".join(row))
        return 0
    private_pem = args.private_key.read_bytes()
    try:
        key = asyncio.run(
            _with_db(
                lambda conn: release(conn, args.request_id, private_pem, args.verified, datetime.now(UTC))
            )
        )
    except ReleaseRefusedError as error:
        print(f"Refused: {error}", file=sys.stderr)
        return 1
    print("Recovery key (give it to the verified owner by a safe route, then clear this screen):")
    print(key)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
