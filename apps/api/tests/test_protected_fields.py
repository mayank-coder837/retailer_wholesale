"""Protected fields: sealed in the database, plain in the program, never in the audit log."""

import io
import os
import uuid
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core import backup, crypto
from app.core.config import Settings
from app.core.deps import get_settings
from app.core.keyring import keyring
from app.scripts import protect_data
from tests.test_accounting_api import books
from tests.test_audit import audit
from tests.test_payroll_api import hire, previous_month, run_for
from tests.test_people_api import make
from tests.test_pricing_api import ok

IBAN = "AE070331234567890123456"


@pytest.fixture(autouse=True)
def clean_keyring() -> Iterator[None]:
    yield
    keyring.data_keys.clear()
    keyring.shared_key = None
    keyring.backup_key = None


async def raw(owner_engine: AsyncEngine, employee_id: str) -> dict[str, str]:
    async with owner_engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT basic_salary, iban, person_code FROM employee WHERE id = :i"), {"i": employee_id}
            )
        ).one()
    return {"basic_salary": row[0], "iban": row[1], "person_code": row[2]}


async def test_with_a_key_the_database_holds_only_ciphertext_and_the_api_reads_plain(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    b = await books(client, "protect1@shop.ae")
    keyring.install(uuid.UUID(b.shop.owner["tenant_id"]), crypto.new_key())
    made = await make(b, iban=IBAN, person_code="1234567")

    stored = await raw(owner_engine, made["id"])
    assert all(v.startswith("enc1:") for v in stored.values())
    assert "3000" not in stored["basic_salary"]
    assert IBAN not in stored["iban"]

    seen = await ok(await client.get(f"/employees/{made['id']}", headers=b.h))
    assert (seen["basic_salary"], seen["iban"], seen["person_code"]) == ("3000.0000", IBAN, "1234567")
    assert seen["monthly_total"] == "4300.5000"


async def test_without_a_key_values_stay_plain_and_sealed_ones_are_refused_not_misread(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    b = await books(client, "protect2@shop.ae")
    tenant = uuid.UUID(b.shop.owner["tenant_id"])
    plain = await make(b, "e1", iban=IBAN)
    assert (await raw(owner_engine, plain["id"]))["iban"] == IBAN  # as before protection existed

    keyring.install(tenant, crypto.new_key())
    sealed = await make(b, "e2", iban=IBAN)
    assert (await ok(await client.get(f"/employees/{plain['id']}", headers=b.h)))[
        "iban"
    ] == IBAN  # both mixed

    keyring.remove(tenant)  # this PC lost the key
    refused = await client.get(f"/employees/{sealed['id']}", headers=b.h)
    assert refused.status_code == 423
    assert refused.json()["code"] == "protected_data_locked"


async def test_the_audit_log_records_that_a_protected_value_changed_never_what_it_was(
    client: AsyncClient,
) -> None:
    b = await books(client, "protect3@shop.ae")
    keyring.install(uuid.UUID(b.shop.owner["tenant_id"]), crypto.new_key())
    made = await make(b, iban=IBAN)
    await ok(await client.patch(f"/employees/{made['id']}", json={"basic_salary": "3999.99"}, headers=b.h))

    entries = await audit(client, b.shop.owner, entity_type="employee", entity_id=made["id"])
    assert {e["action"] for e in entries} == {"create", "update"}
    dump = str(entries)
    assert IBAN not in dump
    assert "3999" not in dump
    assert "3000" not in dump
    update = next(e for e in entries if e["action"] == "update")
    assert update["changes"]["basic_salary"] == ["[protected]", "[protected]"]


async def test_another_business_cannot_read_a_copied_sealed_value(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    one = await books(client, "protect4@shop.ae")
    two = await books(client, "protect5@shop.ae")
    key = crypto.new_key()  # even if both held the same key, the value is bound to its business
    keyring.install(uuid.UUID(one.shop.owner["tenant_id"]), key)
    keyring.install(uuid.UUID(two.shop.owner["tenant_id"]), key)
    mine = await make(one, iban=IBAN)
    theirs = await make(two, iban="AE990000000000000000000")
    copied = (await raw(owner_engine, mine["id"]))["iban"]
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("UPDATE employee SET iban = :v WHERE id = :i"), {"v": copied, "i": theirs["id"]}
        )
    refused = await client.get(f"/employees/{theirs['id']}", headers=two.h)
    assert refused.status_code == 423


async def test_a_payroll_run_adds_up_and_posts_while_its_amounts_are_sealed(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    b = await books(client, "protect6@shop.ae")
    keyring.install(uuid.UUID(b.shop.owner["tenant_id"]), crypto.new_key())
    await hire(b, "E1")
    await hire(b, "E2", basic_salary="2000", housing_allowance="0", transport_allowance="0")
    year, month, _days = previous_month()
    run = await run_for(b, year, month)
    assert (run["total_gross"], run["total_net"]) == ("6300.5000", "6300.5000")
    async with owner_engine.connect() as conn:
        gross = (await conn.execute(text("SELECT gross FROM payroll_line LIMIT 1"))).scalar_one()
    assert gross.startswith("enc1:")
    posted = await b.client.post(f"/payroll/runs/{run['id']}/post", headers=b.h)
    assert posted.status_code == 200, posted.text


# --- sealed backups, the status screen and the seal / unseal script ---------------------------------------


async def fake_dump(command: list[str], _env: dict[str, str]) -> int:
    target = next(part.removeprefix("--file=") for part in command if part.startswith("--file="))
    Path(target).write_bytes(b"PGDMP" + os.urandom(3000))
    return 0


def backup_settings(settings: Settings, tmp_path: Path) -> Settings:
    return settings.model_copy(update={"pg_bin_dir": tmp_path, "backup_dir": tmp_path / "backups"})


async def test_a_backup_is_sealed_when_there_is_a_key_and_opens_with_it(
    settings: Settings, tmp_path: Path
) -> None:
    key = crypto.new_key()
    keyring.shared_key = keyring.backup_key = key
    local = backup_settings(settings, tmp_path)
    written = await backup.run_backup(local, runner=fake_dump)

    assert backup.is_sealed(written)
    assert b"PGDMP" not in written.read_bytes()
    plain = io.BytesIO()
    with written.open("rb") as source:
        crypto.decrypt_stream(source, plain, key)
    assert plain.getvalue().startswith(b"PGDMP")
    with pytest.raises(crypto.DecryptionError), written.open("rb") as source:
        crypto.decrypt_stream(source, io.BytesIO(), crypto.new_key())
    assert not list((tmp_path / "backups").glob("*.sealing"))


async def test_without_a_key_a_backup_is_written_as_before(settings: Settings, tmp_path: Path) -> None:
    written = await backup.run_backup(backup_settings(settings, tmp_path), runner=fake_dump)
    assert not backup.is_sealed(written)
    assert written.read_bytes().startswith(b"PGDMP")


async def test_the_protection_screen_counts_sealed_and_plain_backups(
    app: FastAPI, client: AsyncClient, settings: Settings, tmp_path: Path
) -> None:
    b = await books(client, "protect7@shop.ae")
    local = backup_settings(settings, tmp_path)
    old = await backup.run_backup(local, now=datetime(2026, 10, 1, 2, 0), runner=fake_dump)
    keyring.shared_key = keyring.backup_key = crypto.new_key()
    await backup.run_backup(local, now=datetime(2026, 10, 2, 2, 0), runner=fake_dump)
    app.dependency_overrides[get_settings] = lambda: local
    try:
        status = await ok(await client.get("/system/protection", headers=b.h))
    finally:
        app.dependency_overrides[get_settings] = lambda: settings
    assert old.exists()
    assert status == {
        "fields_protected": True,
        "backups_sealed": True,
        "backups": 2,
        "backups_sealed_count": 1,
        "backups_plain_count": 1,
    }


async def test_sealing_an_existing_database_and_unsealing_it_again_changes_nothing_visible(
    client: AsyncClient, owner_engine: AsyncEngine, settings: Settings
) -> None:
    b = await books(client, "protect8@shop.ae")
    made = await make(b, iban=IBAN, person_code="777")  # written while protection was off: plain
    assert (await raw(owner_engine, made["id"]))["iban"] == IBAN
    key = crypto.new_key()
    keyring.shared_key = key

    changed = await protect_data.run("seal", key, settings.database_url, progress=lambda _m: None)
    assert changed >= 1
    sealed = await raw(owner_engine, made["id"])
    assert all(v.startswith("enc1:") for v in sealed.values())
    seen = await ok(await client.get(f"/employees/{made['id']}", headers=b.h))
    assert (seen["iban"], seen["basic_salary"]) == (IBAN, "3000.0000")
    assert (
        await protect_data.run("seal", key, settings.database_url, progress=lambda _m: None) == 0
    )  # again: no-op

    await protect_data.run("unseal", key, settings.database_url, progress=lambda _m: None)
    assert (await raw(owner_engine, made["id"]))["iban"] == IBAN
