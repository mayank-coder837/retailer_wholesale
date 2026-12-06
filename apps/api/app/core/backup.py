"""Nightly database backups on the main PC (M0.6, ADR 0008).

``pg_dump -Fc`` of the whole database into ``backup_dir``, newest ``backup_keep`` kept, nightly and on
demand (``POST /system/backups``). pg_dump logs in as the read-only backup role
(``backup_database_url``): the API's own login cannot see past row-level security. The password goes
through ``PGPASSWORD``, never the command line. Restores are done by the desktop app with Windows admin
rights, because the API service must be stopped. Backups never leave the main PC through the API: it
lists them and makes new ones, nothing else.

With a backup key (docs/data-protection.md) every backup is sealed with AES-256-GCM before it gets its
final name, so the USB copy and the files on disk are unreadable without the key or the printed recovery
key. The file keeps its ``.dump`` name; the first bytes say whether it is sealed (``is_sealed``).
"""

import asyncio
import json
import logging
import os
import shutil
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, status
from pydantic import BaseModel
from sqlalchemy import make_url

from app.core import crypto
from app.core.authz import PermissionSet
from app.core.config import Settings
from app.core.deps import SettingsDep
from app.core.errors import ConflictError, DomainError
from app.core.keyring import keyring
from app.modules.identity.authz import require

log = logging.getLogger(__name__)
PREFIX = "smartbiz-"
SUFFIX = ".dump"

Runner = Callable[[list[str], dict[str, str]], Awaitable[int]]


def backup_name(now: datetime) -> str:
    return f"{PREFIX}{now:%Y%m%d-%H%M%S}{SUFFIX}"


def dump_command(settings: Settings, target: Path) -> tuple[list[str], dict[str, str]]:
    if settings.pg_bin_dir is None:
        raise ValueError("pg_bin_dir is not configured")
    url = make_url(settings.backup_database_url or settings.database_url)
    command = [
        str(settings.pg_bin_dir / "pg_dump"),
        "--format=custom",
        f"--file={target}",
        f"--host={url.host or '127.0.0.1'}",
        f"--port={url.port or 5432}",
        f"--username={url.username}",
        "--no-password",
        str(url.database),
    ]
    env = {**os.environ, "PGPASSWORD": url.password or ""}
    return command, env


async def _subprocess(command: list[str], env: dict[str, str]) -> int:
    process = await asyncio.create_subprocess_exec(
        *command, env=env, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await process.communicate()
    if process.returncode:
        log.error("pg_dump failed: %s", stderr.decode(errors="replace")[-2000:])
    return process.returncode or 0


def rotate(backup_dir: Path, keep: int) -> list[Path]:
    """Deletes all but the newest ``keep`` backups; returns the deleted files."""
    backups = sorted(backup_dir.glob(f"{PREFIX}*{SUFFIX}"), key=lambda p: p.name, reverse=True)
    removed = backups[keep:]
    for path in removed:
        path.unlink(missing_ok=True)
    return removed


async def run_backup(
    settings: Settings, *, now: datetime | None = None, runner: Runner = _subprocess
) -> Path:
    if settings.backup_dir is None:
        raise ValueError("backup_dir is not configured")
    settings.backup_dir.mkdir(parents=True, exist_ok=True)
    target = settings.backup_dir / backup_name(now or datetime.now())
    partial = target.with_suffix(".partial")
    command, env = dump_command(settings, partial)
    if await runner(command, env) != 0:
        partial.unlink(missing_ok=True)
        raise RuntimeError("pg_dump failed")
    if keyring.backup_key is not None:
        await asyncio.to_thread(seal_file, partial, keyring.backup_key)
    partial.replace(target)  # only complete dumps ever carry the .dump name
    rotate(settings.backup_dir, settings.backup_keep)
    if settings.backup_copy_dir is not None:
        await asyncio.to_thread(copy_out, target, settings.backup_copy_dir, settings.backup_keep)
    return target


def seal_file(path: Path, key: bytes) -> None:
    """Replaces a finished dump with its sealed form; the plain bytes exist only until this returns."""
    sealed = path.with_suffix(".sealing")
    try:
        with path.open("rb") as source, sealed.open("wb") as target:
            crypto.encrypt_stream(source, target, key)
        sealed.replace(path)
    finally:
        sealed.unlink(missing_ok=True)


def is_sealed(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            return handle.read(len(crypto.MAGIC)) == crypto.MAGIC
    except OSError:
        return False


COPY_STATUS = "copy-status.json"


def copy_out(backup: Path, copy_dir: Path, keep: int) -> None:
    """Copies a finished backup to the owner's folder (USB, NAS) with the same rotation.

    A failed copy never fails the backup: the outcome goes to ``copy-status.json`` next to the backups, where
    the app shows it.
    """
    status: dict[str, str | None] = {
        "at": datetime.now(UTC).isoformat(),
        "file": backup.name,
        "error": None,
    }
    try:
        copy_dir.mkdir(parents=True, exist_ok=True)
        partial = copy_dir / f"{backup.name}.partial"
        shutil.copyfile(backup, partial)
        partial.replace(copy_dir / backup.name)
        rotate(copy_dir, keep)
    except OSError as error:
        log.warning("backup copy to %s failed: %s", copy_dir, error)
        status["error"] = f"{type(error).__name__}: {error.strerror or error}"
    (backup.parent / COPY_STATUS).write_text(json.dumps(status), encoding="utf-8")


def copy_status(settings: Settings) -> dict[str, str | None] | None:
    if settings.backup_dir is None:
        return None
    path = settings.backup_dir / COPY_STATUS
    try:
        value: dict[str, str | None] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value


def next_run(now: datetime, hour: int, zone: ZoneInfo) -> datetime:
    """The next ``hour``:00 on the clock of ``zone`` (Asia/Dubai by default), whatever the PC's zone."""
    local = now.astimezone(zone)
    candidate = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    return candidate if candidate > local else candidate + timedelta(days=1)


CATCH_UP_AFTER = timedelta(hours=24)


def needs_catch_up(settings: Settings, now: datetime) -> bool:
    """True when there is no backup younger than a day, e.g. the main PC was switched off at night."""
    newest = max((b.created_at for b in list_backups(settings)), default=None)
    return newest is None or now - newest >= CATCH_UP_AFTER


async def _backup_logged(settings: Settings, kind: str) -> None:
    try:
        async with _running:
            path = await run_backup(settings)
        log.info("%s backup written: %s", kind, path)
    except Exception:  # never let a failed backup stop the next one
        log.exception("%s backup failed", kind)


async def nightly(settings: Settings, *, startup_delay_s: float = 60) -> None:
    """Runs forever (cancelled at shutdown): one backup a day at ``backup_hour`` in ``backup_time_zone``.

    If the main PC was off at that hour, the backup would be skipped. A minute after the
    server starts (PostgreSQL settled), a backup is made at once if the newest is more than a day old.
    """
    await asyncio.sleep(startup_delay_s)
    if needs_catch_up(settings, datetime.now(UTC)):
        await _backup_logged(settings, "catch-up")
    zone = ZoneInfo(settings.backup_time_zone)
    while True:
        now = datetime.now(UTC)
        await asyncio.sleep((next_run(now, settings.backup_hour, zone) - now).total_seconds())
        await _backup_logged(settings, "daily")


# One backup at a time per API process (the nightly job and "back up now" share it).
_running = asyncio.Lock()


class BackupsUnavailableError(DomainError):
    code = "backups_unavailable"
    status = HTTPStatus.SERVICE_UNAVAILABLE
    title = "This server does not keep local backups"


class BackupInProgressError(ConflictError):
    code = "backup_in_progress"
    title = "A backup is already running; try again in a minute"


class BackupOut(BaseModel):
    name: str
    size_bytes: int
    created_at: datetime
    sealed: bool = False


class BackupCopyOut(BaseModel):
    """The last copy to the owner's folder: when, which backup, and the error if it failed."""

    at: datetime
    file: str
    error: str | None


class BackupsOut(BaseModel):
    keep: int
    backups: list[BackupOut]
    copy_dir: str | None = None
    last_copy: BackupCopyOut | None = None


def _describe(path: Path) -> BackupOut:
    stat = path.stat()
    return BackupOut(
        name=path.name,
        size_bytes=stat.st_size,
        created_at=datetime.fromtimestamp(stat.st_mtime, UTC),
        sealed=is_sealed(path),
    )


def list_backups(settings: Settings) -> list[BackupOut]:
    if settings.backup_dir is None or not settings.backup_dir.is_dir():
        return []
    files = sorted(settings.backup_dir.glob(f"{PREFIX}*{SUFFIX}"), key=lambda p: p.name, reverse=True)
    return [_describe(p) for p in files]


def _require_configured(settings: Settings) -> None:
    if settings.backup_dir is None or settings.pg_bin_dir is None:
        raise BackupsUnavailableError()


async def backup_now(settings: Settings, *, runner: Runner = _subprocess) -> Path:
    if _running.locked():
        raise BackupInProgressError()
    async with _running:
        return await run_backup(settings, runner=runner)


router = APIRouter(prefix="/system/backups", tags=["system"])
BackupView = Annotated[PermissionSet, require("backup.view")]
BackupCreate = Annotated[PermissionSet, require("backup.create")]


@router.get("", operation_id="list_backups")
async def list_backups_endpoint(perms: BackupView, settings: SettingsDep) -> BackupsOut:
    perms.require("backup.view")  # tenant-wide: a backup holds the whole database
    _require_configured(settings)
    status = copy_status(settings)
    return BackupsOut(
        keep=settings.backup_keep,
        backups=list_backups(settings),
        copy_dir=str(settings.backup_copy_dir) if settings.backup_copy_dir else None,
        last_copy=BackupCopyOut.model_validate(status) if status else None,
    )


@router.post("", operation_id="create_backup", status_code=status.HTTP_201_CREATED)
async def create_backup_endpoint(perms: BackupCreate, settings: SettingsDep) -> BackupOut:
    perms.require("backup.create")
    _require_configured(settings)
    return _describe(await backup_now(settings))
