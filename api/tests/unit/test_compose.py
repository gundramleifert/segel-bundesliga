"""The Compose stack publishes its ports on the host's loopback unless told otherwise
(REVIEW_2027-01 B.13): the plain-HTTP site and the S3 endpoint are meant to be reached
through the TLS proxy on the host, so a fresh install following the README exposes
nothing. Our server sets them to loopback in its `.env` as well (docs/deploy-server.md)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
COMPOSE = (ROOT / "deploy" / "compose" / "compose.yaml").read_text("utf-8")


def test_every_published_port_defaults_to_loopback():
    published = re.findall(r'^\s*-\s*"(\$\{(\w+):-([^}]*)\}):\d+"', COMPOSE, re.M)
    assert {name for _, name, _ in published} >= {"WEB_PORT", "S3_PORT"}
    for _, name, default in published:
        assert default.startswith("127.0.0.1:"), f"{name} defaults to all interfaces"
    assert not re.search(r'^\s*-\s*"\d+:\d+"', COMPOSE, re.M), "a fixed port on all interfaces"
