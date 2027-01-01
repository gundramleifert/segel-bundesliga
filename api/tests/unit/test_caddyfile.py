"""The web container's Caddy sends the security headers, and its script policy allows the
one inline script of `web/index.html` by its hash (REVIEW_2027-01 L.1).

Editing the theme script changes its hash; without this test the policy would then report
(and, once enforced, block) the script on every page, and nothing here would notice."""

import base64
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CADDYFILE = (ROOT / "deploy" / "compose" / "Caddyfile").read_text("utf-8")
INDEX = (ROOT / "web" / "index.html").read_text("utf-8")


def _policy(name: str) -> str:
    found = re.search(rf'^\s*{re.escape(name)} "([^"]*)"', CADDYFILE, re.M)
    assert found, f"{name} is not set in deploy/compose/Caddyfile"
    return found.group(1)


def test_every_inline_script_is_allowed_by_its_hash():
    scripts = re.findall(r"<script>(.*?)</script>", INDEX, re.S)
    assert scripts, "web/index.html has no inline script — drop its hash from the policy"
    script_src = next(
        d for d in _policy("Content-Security-Policy-Report-Only").split(";") if "script-src" in d
    )
    allowed = set(re.findall(r"'sha256-([^']+)'", script_src))
    hashes = {base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in scripts}
    assert hashes == allowed, "update script-src's sha256 in deploy/compose/Caddyfile"


def test_the_security_headers_are_sent():
    for name in (
        "Strict-Transport-Security",
        "X-Content-Type-Options",
        "Referrer-Policy",
        "X-Frame-Options",
        "Permissions-Policy",
    ):
        assert _policy(name)
    assert "frame-ancestors 'none'" in _policy("Content-Security-Policy")
