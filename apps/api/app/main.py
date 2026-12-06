"""FastAPI application factory."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.core import backup, discovery, escrow, health, pairing, protection
from app.core.config import Environment, JobsBackend, Settings, get_settings
from app.core.csp import API_POLICY, web_policy
from app.core.db import create_engine, create_sessionmaker
from app.core.errors import register_error_handlers
from app.core.hardening import HardeningMiddleware
from app.core.idempotency import IdempotencyMiddleware
from app.core.jobs import Worker
from app.core.keyring import keyring
from app.core.ratelimit import RateLimitMiddleware
from app.core.request_id import RequestIdMiddleware
from app.core.storage import LocalStorage
from app.modules.accounting import router as accounting_router
from app.modules.ai import router as ai_router
from app.modules.approvals import router as approvals_router
from app.modules.banking import router as banking_router
from app.modules.catalog import router as catalog_router
from app.modules.costcentres import router as costcentres_router
from app.modules.counting import router as counting_router
from app.modules.documents import router as documents_router
from app.modules.einvoice import router as einvoice_router
from app.modules.identity import roles_router
from app.modules.identity import router as identity_router
from app.modules.imports import router as imports_router
from app.modules.inventory import router as inventory_router
from app.modules.parties import router as parties_router
from app.modules.pdc import router as pdc_router
from app.modules.people import payroll_router
from app.modules.people import router as people_router
from app.modules.platform import attachments
from app.modules.platform import router as platform_router
from app.modules.pos import router as pos_router
from app.modules.pricing import router as pricing_router
from app.modules.purchasing import router as purchasing_router
from app.modules.reminders import router as reminders_router
from app.modules.reporting import router as reporting_router
from app.modules.sales import router as sales_router
from app.modules.sync import daemon as sync_daemon
from app.modules.sync import router as sync_router
from app.modules.tax import router as tax_router
from app.modules.tenancy import router as tenancy_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        app.state.engine = engine
        app.state.sessionmaker = create_sessionmaker(engine)
        app.state.storage = LocalStorage(settings.files_dir)
        attachments.configure(app.state.storage)
        worker = Worker(app.state.sessionmaker)
        app.state.worker = worker
        if settings.worker_enabled and settings.jobs_backend is JobsBackend.INPROCESS:
            worker.start()
        backups = (
            asyncio.create_task(backup.nightly(settings), name="smartbiz-backups")
            if settings.backup_dir and settings.pg_bin_dir
            else None
        )
        finder = await discovery.start(settings)
        syncing = await sync_daemon.start(settings, app.state.sessionmaker)
        yield
        if syncing is not None:
            syncing.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await syncing
        if finder is not None:
            finder.close()
        if backups is not None:
            backups.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await backups
        await worker.stop()
        await engine.dispose()

    docs_on = settings.environment is not Environment.PROD  # the API's map is not published on a live system
    app = FastAPI(
        title=f"{settings.product.name} API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if docs_on else None,
        redoc_url="/redoc" if docs_on else None,
        openapi_url="/openapi.json" if docs_on else None,
    )
    app.dependency_overrides[get_settings] = lambda: settings
    keyring.load(settings.data_keys, settings.data_key, settings.backup_key)
    # Last added runs first: rate limit → hardening → request id → CORS → idempotency → routes.
    app.add_middleware(IdempotencyMiddleware, settings=settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        # The web app sends the HttpOnly refresh cookie to /auth (M0.5). Only explicitly listed origins.
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "Idempotent-Replayed"],
    )
    app.add_middleware(RequestIdMiddleware)
    policy = web_policy(settings.web_dir) if settings.web_dir is not None else API_POLICY
    app.add_middleware(HardeningMiddleware, max_body_bytes=settings.max_upload_bytes, csp=policy)
    if settings.rate_limit_enabled:
        # Outermost: a flood is refused before anything else spends time on it.
        app.add_middleware(
            RateLimitMiddleware,
            per_minute=settings.rate_limit_per_minute,
            auth_per_minute=settings.rate_limit_auth_per_minute,
            auth_burst=settings.rate_limit_auth_burst,
            max_in_flight=settings.max_in_flight_requests,
            trust_proxy_headers=settings.trust_proxy_headers,
        )
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(identity_router.router)
    app.include_router(tenancy_router.router)
    app.include_router(roles_router.router)
    app.include_router(platform_router.router)
    app.include_router(catalog_router.router)
    app.include_router(pricing_router.router)
    app.include_router(parties_router.router)
    app.include_router(accounting_router.router)
    app.include_router(inventory_router.router)
    app.include_router(purchasing_router.router)
    app.include_router(sales_router.router)
    app.include_router(pdc_router.router)
    app.include_router(tax_router.router)
    app.include_router(reporting_router.router)
    app.include_router(imports_router.router)
    app.include_router(ai_router.router)
    app.include_router(banking_router.router)
    app.include_router(approvals_router.router)
    app.include_router(counting_router.router)
    app.include_router(costcentres_router.router)
    app.include_router(einvoice_router.router)
    app.include_router(reminders_router.router)
    app.include_router(people_router.router)
    app.include_router(payroll_router.router)
    app.include_router(pos_router.router)
    app.include_router(sync_router.router)
    app.include_router(documents_router.router)
    app.include_router(pairing.router)
    app.include_router(backup.router)
    app.include_router(protection.router)
    app.include_router(escrow.router)
    if settings.web_dir is not None:
        # The main PC's API also serves the app itself: one origin for the main PC and office PCs (M0.6).
        # Mounted last, so every API route above takes precedence.
        app.mount("/", StaticFiles(directory=settings.web_dir, html=True), name="web")
    return app


app = create_app()
