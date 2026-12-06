"""Response headers that close common browser attacks, and a cap on how large a request may be.

The cap looks at the declared ``Content-Length`` and refuses before the body is read, so a huge upload cannot
fill the disk or memory. The upload endpoints also stop reading at their own limit (chunked bodies).
"""

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=()"),
    (b"x-permitted-cross-domain-policies", b"none"),
)
HSTS = (b"strict-transport-security", b"max-age=31536000")
# The interactive API pages (development only) load their own scripts: leave them without the policy.
NO_POLICY_PATHS = ("/docs", "/redoc")
# The built web app's files are the same for everyone and fingerprinted: they may be cached.
STATIC_PREFIXES = ("/assets/",)
# Room for the multipart envelope around a file that is itself at the file limit.
ENVELOPE_BYTES = 1024 * 1024


class HardeningMiddleware:
    def __init__(self, app: ASGIApp, *, max_body_bytes: int, csp: str | None = None) -> None:
        self.app = app
        self.csp = csp
        self.max_body_bytes = max_body_bytes + ENVELOPE_BYTES

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                present = {name for name, _ in message.get("headers", [])}
                extra = [h for h in HEADERS if h[0] not in present]
                # What the server sends is private to whoever asked: no browser or proxy keeps a copy.
                if b"cache-control" not in present and not scope["path"].startswith(STATIC_PREFIXES):
                    extra.append((b"cache-control", b"no-store"))
                if (
                    self.csp
                    and b"content-security-policy" not in present
                    and not scope["path"].startswith(NO_POLICY_PATHS)
                ):
                    extra.append((b"content-security-policy", self.csp.encode("ascii")))
                if scope.get("scheme") == "https" and HSTS[0] not in present:
                    extra.append(HSTS)
                message.setdefault("headers", []).extend(extra)
            await send(message)

        if b"%00" in scope.get("query_string", b"").lower():
            # A NUL character cannot be stored and means nothing in a search or an id: refuse it at the door.
            body = json.dumps(
                {
                    "type": "about:blank",
                    "title": "Invalid characters",
                    "status": 400,
                    "code": "invalid_characters",
                }
            ).encode()
            await send_with_headers(
                {
                    "type": "http.response.start",
                    "status": 400,
                    "headers": [
                        (b"content-type", b"application/problem+json"),
                        (b"content-length", str(len(body)).encode()),
                    ],
                }
            )
            await send_with_headers({"type": "http.response.body", "body": body})
            return
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_body_bytes:
            body = json.dumps(
                {
                    "type": "about:blank",
                    "title": "The request is too large",
                    "status": 413,
                    "code": "request_too_large",
                }
            ).encode()
            await send_with_headers(
                {
                    "type": "http.response.start",
                    "status": 413,
                    "headers": [
                        (b"content-type", b"application/problem+json"),
                        (b"content-length", str(len(body)).encode()),
                        (b"connection", b"close"),
                    ],
                }
            )
            await send_with_headers({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send_with_headers)
