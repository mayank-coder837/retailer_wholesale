"""Lost recovery key: escrow wrap and unwrap, the owner's request, and the administrator's release checks."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core import crypto
from app.core.config import Settings
from app.scripts import escrow as escrow_tool
from app.scripts import protect_data
from tests.api_helpers import bearer
from tests.test_accounting_api import books
from tests.test_pricing_api import ok
from tests.test_roles_api import add_member, login

REASON = "The old PC was stolen and the printed key was lost in the move."


@pytest.fixture(scope="module")
def platform() -> tuple[bytes, bytes]:
    return crypto.make_escrow_keypair()


async def put_escrow(
    engine: AsyncEngine, tenant: str, key: bytes, public_pem: bytes, *, wrapped_with: bytes | None = None
) -> None:
    wrapped = crypto.wrap_for_escrow(key, wrapped_with or public_pem)
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO key_escrow (id, tenant_id, wrapped_key, fingerprint) VALUES (:i, :t, :w, :f)"),
            {"i": uuid.uuid4(), "t": tenant, "w": wrapped, "f": crypto.escrow_fingerprint(public_pem)},
        )


def test_the_data_key_is_wrapped_for_the_platform_and_only_its_private_key_opens_it(
    platform: tuple[bytes, bytes],
) -> None:
    private, public = platform
    key = crypto.new_key()
    wrapped = crypto.wrap_for_escrow(key, public)
    assert crypto.unwrap_from_escrow(wrapped, private) == key
    assert crypto.wrap_for_escrow(key, public) != wrapped  # OAEP is randomised
    other_private, other_public = crypto.make_escrow_keypair()
    with pytest.raises(crypto.DecryptionError):
        crypto.unwrap_from_escrow(wrapped, other_private)
    assert crypto.escrow_fingerprint(public) == crypto.escrow_fingerprint(public)
    assert crypto.escrow_fingerprint(public) != crypto.escrow_fingerprint(other_public)


async def test_only_the_owner_can_ask_and_only_when_an_escrow_copy_exists(
    client: AsyncClient, owner_engine: AsyncEngine, platform: tuple[bytes, bytes]
) -> None:
    b = await books(client, "escrow1@shop.ae")
    tenant = b.shop.owner["tenant_id"]
    path = "/system/protection/recovery-requests"

    nothing = await client.post(path, json={"reason": REASON}, headers=b.h)
    assert (nothing.status_code, nothing.json()["code"]) == (409, "no_escrow")
    assert (await ok(await client.get("/system/protection/escrow", headers=b.h)))["active"] is False

    await put_escrow(owner_engine, tenant, crypto.new_key(), platform[1])
    await add_member(client, b.shop, "sales@shop.ae", "salesperson")
    sales = bearer(await login(client, "sales@shop.ae"))
    assert (await client.post(path, json={"reason": REASON}, headers=sales)).status_code == 403
    assert (await client.get("/system/protection/escrow", headers=sales)).status_code == 403

    made = await ok(await client.post(path, json={"reason": REASON}, headers=b.h), 201)
    assert made["status"] == "pending"
    wait = datetime.fromisoformat(made["release_after"]) - datetime.fromisoformat(made["created_at"])
    assert wait >= timedelta(hours=47)  # the real owner has two days to cancel a request they did not make
    again = await client.post(path, json={"reason": REASON}, headers=b.h)
    assert (again.status_code, again.json()["code"]) == (409, "recovery_already_requested")
    short = await client.post(path, json={"reason": "lost"}, headers=b.h)
    assert short.status_code == 422

    seen = await ok(await client.get("/system/protection/escrow", headers=b.h))
    assert seen["active"] is True
    assert seen["fingerprint"] == crypto.escrow_fingerprint(platform[1])
    assert [r["status"] for r in seen["requests"]] == ["pending"]

    cancelled = await ok(await client.post(f"{path}/{made['id']}/cancel", headers=b.h))
    assert cancelled["status"] == "cancelled"
    assert (await client.post(f"{path}/{made['id']}/cancel", headers=b.h)).status_code == 404
    assert (await client.post(path, json={"reason": REASON}, headers=b.h)).status_code == 201  # may ask again


async def test_another_business_sees_none_of_it(
    client: AsyncClient, owner_engine: AsyncEngine, platform: tuple[bytes, bytes]
) -> None:
    one = await books(client, "escrow2@shop.ae")
    two = await books(client, "escrow3@shop.ae")
    await put_escrow(owner_engine, one.shop.owner["tenant_id"], crypto.new_key(), platform[1])
    await client.post("/system/protection/recovery-requests", json={"reason": REASON}, headers=one.h)
    theirs = await ok(await client.get("/system/protection/escrow", headers=two.h))
    assert (theirs["active"], theirs["requests"]) == (False, [])


async def test_release_checks_the_administrator_the_wait_the_note_and_the_key(
    client: AsyncClient, owner_engine: AsyncEngine, platform: tuple[bytes, bytes]
) -> None:
    private, public = platform
    b = await books(client, "escrow4@shop.ae")
    tenant = b.shop.owner["tenant_id"]
    key = crypto.new_key()
    await put_escrow(owner_engine, tenant, key, public)
    made = await ok(
        await client.post("/system/protection/recovery-requests", json={"reason": REASON}, headers=b.h), 201
    )
    request_id = uuid.UUID(made["id"])
    soon = datetime.now(UTC)
    later = soon + timedelta(hours=49)
    note = "Called the owner on the number on the trade licence and checked their Emirates ID"

    async def attempt(private_pem: bytes, when: datetime, why: str = note) -> str:
        async with owner_engine.begin() as conn:
            return await escrow_tool.release(conn, request_id, private_pem, why, when)

    with pytest.raises(escrow_tool.ReleaseRefusedError, match="waiting period"):
        await attempt(private, soon)
    with pytest.raises(escrow_tool.ReleaseRefusedError, match="identity"):
        await attempt(private, later, "ok")
    with pytest.raises(escrow_tool.ReleaseRefusedError, match="does not match"):
        await attempt(crypto.make_escrow_keypair()[0], later)  # someone without the platform's private key

    released = await attempt(private, later)
    assert crypto.key_from_recovery(released) == key
    with pytest.raises(escrow_tool.ReleaseRefusedError, match="released"):
        await attempt(private, later)  # once only

    async with owner_engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT status, identity_note FROM key_recovery_request WHERE id = :i"),
                {"i": request_id},
            )
        ).one()
        audited = (
            await conn.execute(
                text("SELECT action, reason FROM audit_log WHERE entity_id = :i AND action = 'override'"),
                {"i": request_id},
            )
        ).one()
    assert row[0] == "released"
    assert "Emirates ID" in row[1]
    assert "released" in audited[1]
    assert released not in str(audited)  # the key itself is never logged


async def test_turning_protection_on_stores_one_escrow_copy_per_business_once(
    client: AsyncClient, owner_engine: AsyncEngine, settings: Settings, platform: tuple[bytes, bytes]
) -> None:
    a = await books(client, "escrow5@shop.ae")
    c = await books(client, "escrow6@shop.ae")
    wrapped = crypto.wrap_for_escrow(crypto.new_key(), platform[1])
    fingerprint = crypto.escrow_fingerprint(platform[1])
    first = await protect_data.store_escrow(settings.database_url, wrapped, fingerprint)
    assert first >= 2  # at least these two businesses
    assert await protect_data.store_escrow(settings.database_url, wrapped, fingerprint) == 0
    for shop in (a, c):
        seen = await ok(await client.get("/system/protection/escrow", headers=shop.h))
        assert seen["active"] is True
