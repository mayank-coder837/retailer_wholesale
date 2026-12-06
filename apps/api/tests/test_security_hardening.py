"""Security: rate limits, overload, response headers, injection attempts, safe search, production."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient
from starlette.types import Receive, Scope, Send

from app.core.config import Environment, Settings
from app.core.csp import API_POLICY, inline_script_hashes, web_policy
from app.core.ratelimit import RateLimitMiddleware
from app.core.search import ESCAPE, contains
from app.main import create_app
from tests.api_helpers import bearer
from tests.test_accounting_api import books
from tests.test_pricing_api import ok

Asgi = Callable[[Scope, Receive, Send], Awaitable[None]]


async def hello(scope: Scope, receive: Receive, send: Send) -> None:
    """The smallest ASGI app: answers 200 at once."""
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"2")]})
    await send({"type": "http.response.body", "body": b"ok"})


def limited(app: Asgi = hello, **more: Any) -> RateLimitMiddleware:
    settings: dict[str, Any] = {
        "per_minute": 5,
        "auth_per_minute": 3,
        "auth_burst": 3,
        "max_in_flight": 100,
        **more,
    }
    return RateLimitMiddleware(app, **settings)


def over(app: Asgi, client: tuple[str, int] = ("10.0.0.1", 5000)) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app, client=client), base_url="http://test")


# --- rate limits ----------------------------------------------------------


async def test_a_client_over_its_allowance_is_told_to_wait_and_others_are_not_affected() -> None:
    app = limited()
    async with over(app) as noisy, over(app, ("10.0.0.2", 5000)) as quiet:
        assert [(await noisy.get("/parties")).status_code for _ in range(5)] == [200] * 5
        refused = await noisy.get("/parties")
        assert refused.status_code == 429
        assert refused.json()["code"] == "rate_limited"
        assert int(refused.headers["retry-after"]) >= 1
        assert refused.headers["content-type"] == "application/problem+json"
        assert (await quiet.get("/parties")).status_code == 200  # someone else is not punished


async def test_sign_in_has_a_much_smaller_allowance_than_everything_else() -> None:
    app = limited()
    async with over(app) as c:
        assert [(await c.post("/auth/login", json={})).status_code for _ in range(3)] == [200] * 3
        assert (await c.post("/auth/login", json={})).status_code == 429
        assert (await c.post("/auth/signup", json={})).status_code == 429  # sign-in and sign-up share it
        assert (await c.get("/parties")).status_code == 200  # reading has its own allowance
        assert (await c.post("/auth/refresh")).status_code == 200  # a token refresh cannot be guessed: normal


async def test_health_checks_are_never_limited() -> None:
    app = limited(per_minute=1)
    async with over(app) as c:
        assert [(await c.get("/health")).status_code for _ in range(20)] == [200] * 20


async def test_an_office_signing_in_together_gets_through_but_a_guessing_script_is_slowed() -> None:
    app = limited(auth_per_minute=15, auth_burst=60)
    async with over(app) as c:
        # 40 people at 8 a.m. behind one address: all let in.
        assert [(await c.post("/auth/login", json={})).status_code for _ in range(40)] == [200] * 40
        for _ in range(20):
            await c.post("/auth/login", json={})
        assert (await c.post("/auth/login", json={})).status_code == 429  # burst spent: 15 a minute from here


def test_tokens_come_back_over_time_so_a_burst_is_allowed_but_the_average_is_capped() -> None:
    app = limited(per_minute=60)  # one token a second
    key = ("10.0.0.1", "general")
    assert all(app.take(key, 60, now=0.0) == 0.0 for _ in range(60))  # the burst
    wait = app.take(key, 60, now=0.0)
    assert 0.9 < wait <= 1.0  # the next one in about a second
    assert app.take(key, 60, now=2.0) == 0.0  # two seconds later there are tokens again


async def test_the_forwarded_address_is_ignored_unless_a_proxy_is_trusted() -> None:
    plain = limited()
    async with over(plain) as c:
        for i in range(5):
            await c.get("/parties", headers={"x-forwarded-for": f"9.9.9.{i}"})  # a fresh "address" each time
        assert (await c.get("/parties", headers={"x-forwarded-for": "9.9.9.9"})).status_code == 429
    behind = limited(trust_proxy_headers=True)
    async with over(behind) as c:
        for i in range(6):
            assert (await c.get("/parties", headers={"x-forwarded-for": f"9.9.9.{i}"})).status_code == 200


async def test_when_too_many_requests_are_in_flight_the_next_is_told_the_server_is_busy_at_once() -> None:
    release = asyncio.Event()

    async def slow(scope: Scope, receive: Receive, send: Send) -> None:
        await release.wait()
        await hello(scope, receive, send)

    app = limited(slow, per_minute=1000, max_in_flight=2)
    async with (
        over(app, ("10.0.0.1", 1)) as a,
        over(app, ("10.0.0.2", 1)) as b,
        over(app, ("10.0.0.3", 1)) as c,
    ):
        first = asyncio.create_task(a.get("/sales"))
        second = asyncio.create_task(b.get("/sales"))
        await asyncio.sleep(0.05)
        busy = await c.get("/sales")
        assert busy.status_code == 503
        assert busy.json()["code"] == "server_busy"
        assert busy.headers["retry-after"] == "2"
        release.set()
        assert [(await first).status_code, (await second).status_code] == [200, 200]
        assert (await c.get("/sales")).status_code == 200  # and it recovers when the work is done
    assert app.in_flight == 0


async def test_idle_buckets_are_dropped_so_the_limiter_cannot_fill_the_memory() -> None:
    app = limited()
    for i in range(20_005):
        app.take((f"10.1.{i // 250}.{i % 250}", "general"), 5, now=0.0)
    app.take(("10.9.9.9", "general"), 5, now=1000.0)  # long after: the idle ones go
    assert len(app.buckets) < 100


# --- the headers the server sends ----------------------------------------------------------


async def test_every_response_is_private_and_framing_scripts_and_cross_site_use_are_shut(
    client: AsyncClient,
) -> None:
    b = await books(client, "sec1@shop.ae")
    response = await client.get("/parties", params={"q": ""}, headers=b.h)
    h = response.headers
    assert h["cache-control"] == "no-store"
    assert h["content-security-policy"] == API_POLICY
    assert h["x-frame-options"] == "DENY"
    assert h["x-content-type-options"] == "nosniff"
    assert h["cross-origin-resource-policy"] == "same-origin"
    assert "camera=()" in h["permissions-policy"]
    assert "strict-transport-security" not in h  # only over HTTPS


async def test_over_https_the_browser_is_told_to_stay_on_https(app: Any) -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="https://test") as c:
        assert "max-age" in (await c.get("/health")).headers["strict-transport-security"]


def test_the_web_apps_one_inline_script_is_allowed_by_its_hash_and_nothing_else_inline(
    tmp_path: Path,
) -> None:
    (tmp_path / "index.html").write_text(
        '<html><head><script>document.x = 1;</script><script src="/a.js"></script></head></html>',
        encoding="utf-8",
    )
    [one] = inline_script_hashes((tmp_path / "index.html").read_text(encoding="utf-8"))
    assert one.startswith("'sha256-")
    policy = web_policy(tmp_path)
    assert f"script-src 'self' {one}" in policy
    assert "'unsafe-inline'" not in policy.split("style-src")[0]  # scripts: never
    assert "object-src 'none'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "connect-src 'self'" in policy


# --- production ----------------------------------------------------------


async def test_a_live_system_does_not_publish_the_apis_map() -> None:
    live = create_app(Settings(environment=Environment.PROD, jwt_secret="x" * 48))
    async with over(live) as c:
        assert [(await c.get(p)).status_code for p in ("/docs", "/redoc", "/openapi.json")] == [404, 404, 404]
    dev = create_app(Settings(environment=Environment.DEV))
    async with over(dev) as c:
        assert (await c.get("/openapi.json")).status_code == 200


# --- injection and odd input ----------------------------------------------------------

PAYLOADS = [
    "'; DROP TABLE party; --",
    "' OR '1'='1",
    '" OR ""="',
    "1; SELECT pg_sleep(5)",
    "%' UNION SELECT NULL,NULL,NULL --",
    "\\",
    "%",
    "_" * 200,
    "%" * 500,
    "\x00",
    "${jndi:ldap://x}",
    "<script>alert(1)</script>",
    "../../etc/passwd",
]


async def test_attack_text_in_every_search_is_just_text_and_nothing_breaks(client: AsyncClient) -> None:
    b = await books(client, "sec2@shop.ae")
    searches = [("/parties", "q"), ("/products", "q"), ("/employees", "q")]
    for payload in PAYLOADS:
        for path, field in searches:
            params: dict[str, str] = {field: payload}
            if path == "/employees":
                params["business_id"] = b.shop.business_id
            response = await client.get(path, params=params, headers=b.h)
            assert response.status_code in (200, 400, 422), (
                path,
                payload,
                response.status_code,
                response.text[:200],
            )
    # The table is still there and the sample customer is still found.
    found = await ok(await client.get("/parties", params={"q": "Ali"}, headers=b.h))
    assert [p["name_en"] for p in found] == ["Ali Traders"]


async def test_attack_text_in_a_name_is_stored_as_text_and_comes_back_unchanged(client: AsyncClient) -> None:
    b = await books(client, "sec3@shop.ae")
    name = "Robert'); DROP TABLE party;--"
    made = await ok(
        await client.post(
            "/parties", json={"name_en": name, "name_ar": "x", "is_customer": True}, headers=b.h
        ),
        201,
    )
    assert made["name_en"] == name
    again = await ok(await client.get(f"/parties/{made['id']}", headers=b.h))
    assert again["name_en"] == name
    assert len(await ok(await client.get("/parties", headers=b.h))) >= 2  # nothing was dropped


async def test_malformed_ids_logins_and_tokens_are_refused_cleanly_never_with_a_server_error(
    client: AsyncClient,
) -> None:
    b = await books(client, "sec4@shop.ae")
    for path in ("/parties/not-a-uuid", "/parties/' OR 1=1 --", "/employees/%00", "/products/../../x"):
        assert (await client.get(path, headers=b.h)).status_code in (404, 422), path
    login = await client.post("/auth/login", json={"email": "a' OR '1'='1", "password": "x"})
    assert login.status_code in (401, 422)
    for bad in ("Bearer ", "Bearer null", "Bearer a.b.c", "Basic Zm9vOmJhcg==", "Bearer " + "A" * 5000):
        assert (await client.get("/parties", headers={"Authorization": bad})).status_code in (401, 403, 422)
    forged = {**b.h, "X-Tenant-Id": "00000000-0000-0000-0000-000000000000"}
    assert (
        await client.get("/parties", headers=forged)
    ).status_code == 200  # a header cannot pick another tenant


async def test_a_percent_sign_in_a_search_means_a_percent_sign_not_everything(client: AsyncClient) -> None:
    b = await books(client, "sec5@shop.ae")
    assert await ok(await client.get("/parties", params={"q": "%"}, headers=b.h)) == []
    assert (
        await ok(await client.get("/parties", params={"q": "A_i"}, headers=b.h)) == []
    )  # _ is not "any one"
    assert len(await ok(await client.get("/parties", params={"q": "ali"}, headers=b.h))) == 1


def test_search_text_is_escaped_and_cut_to_a_sane_length() -> None:
    assert contains("100%") == "%100\\%%"
    assert contains("a_b") == "%a\\_b%"
    assert contains("a\\b") == "%a\\\\b%"
    assert contains("  gulf  ") == "%gulf%"
    assert len(contains("x" * 1000)) == 102
    assert ESCAPE == "\\"


async def test_cross_tenant_reads_stay_closed_whatever_is_sent(client: AsyncClient) -> None:
    mine = await books(client, "sec6a@shop.ae")
    theirs = await books(client, "sec6b@shop.ae")
    assert (await client.get(f"/parties/{theirs.customer}", headers=mine.h)).status_code == 404
    other = bearer(theirs.shop.owner)
    assert len(await ok(await client.get("/parties", params={"q": "Ali"}, headers=other))) == 1


async def test_a_nul_character_inside_a_body_is_a_clean_422_not_a_server_error(client: AsyncClient) -> None:
    b = await books(client, "sec7@shop.ae")
    sent = await client.post(
        "/parties", json={"name_en": "Bad\u0000name", "name_ar": "x", "is_customer": True}, headers=b.h
    )
    assert sent.status_code == 422
    assert sent.json()["code"] == "invalid_input"
    assert len(await ok(await client.get("/parties", headers=b.h))) >= 1  # the server and database are fine
