"""The Content-Security-Policy this server sends.

The server answers for two things from one address: the API (JSON) and, on a main PC, the built web app
that the desktop window and the office PCs load. A page may only run the scripts, styles and connections
it needs, so a script injected through some hole cannot run, call out to another site, or embed the app in
another page.

The web app has one small inline script (it sets the dark theme before the page paints). A policy cannot
say "this one inline script": it names it by its hash, worked out here from the built page.
"""

import base64
import hashlib
import re
from pathlib import Path

API_POLICY = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
# The invoice preview is a sandboxed frame inside the app (its own scripts are off), hence frame-src 'self'.
_INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.S | re.I)


def inline_script_hashes(html: str) -> list[str]:
    return [
        "'sha256-" + base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii") + "'"
        for body in _INLINE_SCRIPT.findall(html)
        if body.strip()
    ]


def web_policy(web_dir: Path) -> str:
    """The policy for the built web app in ``web_dir`` (same-origin only, plus its own inline script)."""
    page = web_dir / "index.html"
    hashes = inline_script_hashes(page.read_text(encoding="utf-8")) if page.is_file() else []
    script = " ".join(["'self'", *hashes])
    return "; ".join(
        [
            "default-src 'self'",
            f"script-src {script}",
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data: blob:",
            "font-src 'self' data:",
            "connect-src 'self'",
            "frame-src 'self'",
            "object-src 'none'",
            "base-uri 'self'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        ]
    )
