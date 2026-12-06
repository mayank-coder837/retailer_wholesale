"""Rate limits and overload protection, in front of everything else (ASGI middleware).

Two protections, both answering fast instead of letting requests pile up:

* **Rate limit** per client address, as a token bucket (a burst is allowed, the average rate is capped).
  Sign-in and sign-up have a slow sustained rate, with a burst big enough for an office signing in at the same
  moment: they are what a password-guessing script hits, and they cost the most CPU (argon2). A refused
  request gets ``429`` with ``Retry-After``. Token refresh cannot be guessed and gets the normal allowance.
* **Concurrency cap**: at most ``max_in_flight`` requests are being worked on at once. The next one gets
  ``503`` with ``Retry-After`` straight away, so a flood makes the server say "busy" quickly and keeps
  the requests it already has moving, rather than queueing without end until everything times out.

State is in memory (one bucket per address and kind), purged when idle, so it cannot itself grow without
limit. Health checks are never limited. Behind a proxy, ``trust_proxy_headers`` makes the client address
the first ``X-Forwarded-For`` entry; otherwise that header is ignored, because anyone can send it.
"""

import json
import math
import time
from dataclasses import dataclass

from starlette.types import ASGIApp, Message, Receive, Scope, Send

AUTH_PATHS = ("/auth/login", "/auth/signup", "/auth/password")
EXEMPT_PREFIXES = ("/health",)
MAX_BUCKETS = 20_000
IDLE_SECONDS = 180.0


@dataclass(slots=True)
class Bucket:
    tokens: float
    updated: float


class RateLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        per_minute: int,
        auth_per_minute: int,
        auth_burst: int,
        max_in_flight: int,
        trust_proxy_headers: bool = False,
    ) -> None:
        self.app = app
        self.per_minute = per_minute
        self.auth_per_minute = auth_per_minute
        self.auth_burst = auth_burst
        self.max_in_flight = max_in_flight
        self.trust_proxy_headers = trust_proxy_headers
        self.buckets: dict[tuple[str, str], Bucket] = {}
        self.in_flight = 0

    # --- who is asking -------------------------------------------------------------------------------------

    def client(self, scope: Scope) -> str:
        if self.trust_proxy_headers:
            forwarded = dict(scope["headers"]).get(b"x-forwarded-for", b"").decode("latin-1")
            first: str = forwarded.split(",")[0].strip()
            if first:
                return first
        peer = scope.get("client")
        return str(peer[0]) if peer else "unknown"

    @staticmethod
    def kind(scope: Scope) -> str:
        path: str = scope["path"]
        if scope["method"] == "POST" and path.startswith(AUTH_PATHS):
            return "auth"
        return "general"

    # --- the bucket ----------------------------------------------------------------------------------------

    def take(self, key: tuple[str, str], limit: int, now: float, burst: int | None = None) -> float:
        """0 when the request may go ahead, else the seconds to wait before the next token.

        ``limit`` is the average per minute; ``burst`` is how many may come at once (default: a minute's)."""
        capacity = float(burst if burst is not None else limit)
        if len(self.buckets) > MAX_BUCKETS:
            self.buckets = {k: b for k, b in self.buckets.items() if now - b.updated < IDLE_SECONDS}
        rate = limit / 60.0
        bucket = self.buckets.get(key)
        if bucket is None:
            bucket = self.buckets[key] = Bucket(tokens=capacity, updated=now)
        bucket.tokens = min(capacity, bucket.tokens + (now - bucket.updated) * rate)
        bucket.updated = now
        if bucket.tokens >= 1.0:
            bucket.tokens -= 1.0
            return 0.0
        return (1.0 - bucket.tokens) / rate

    # --- the request ---------------------------------------------------------------------------------------

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"].startswith(EXEMPT_PREFIXES):
            await self.app(scope, receive, send)
            return
        kind = self.kind(scope)
        limit, burst = (self.auth_per_minute, self.auth_burst) if kind == "auth" else (self.per_minute, None)
        wait = self.take((self.client(scope), kind), limit, time.monotonic(), burst)
        if wait > 0:
            await self.refuse(send, 429, "rate_limited", "Too many requests: slow down", math.ceil(wait))
            return
        if self.in_flight >= self.max_in_flight:
            await self.refuse(send, 503, "server_busy", "The server is busy: try again in a moment", 2)
            return
        self.in_flight += 1
        try:
            await self.app(scope, receive, send)
        finally:
            self.in_flight -= 1

    @staticmethod
    async def refuse(send: Send, status: int, code: str, title: str, retry_after: int) -> None:
        body = json.dumps(
            {
                "type": "about:blank",
                "title": title,
                "status": status,
                "code": code,
                "retry_after": retry_after,
            }
        ).encode()
        start: Message = {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/problem+json"),
                (b"content-length", str(len(body)).encode()),
                (b"retry-after", str(retry_after).encode()),
                (b"cache-control", b"no-store"),
            ],
        }
        await send(start)
        await send({"type": "http.response.body", "body": body})
