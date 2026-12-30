"""The areas of the MCP endpoint (Story S-11, decided 2026-12-29): one endpoint per area of
the site as people know it — ``/api/mcp/office``, ``/api/mcp/club``, … — beside
``/api/mcp`` with everything.

**Written once, as data**: ``web/src/lib/workspace.json``, the declaration the workspace
is built from. An area takes the routes of the workspace sections it names (``sections``:
a kind, or ``kind/group``) and the ``paths`` beside them — a path prefix with everything
under it, or one route as ``METHOD /path``. ``app/mcp.py`` builds the endpoints from it,
the token routes check a token's areas against it, and *Me › Access tokens* shows its
lines from the same file (``web/src/lib/mcp.ts``).
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

#: The shared declaration — in the repository beside the frontend; in the API's image at
#: the same place relative to the package (``deploy/compose/api.Dockerfile``).
WORKSPACE_JSON = Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "workspace.json"

_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")


@cache
def _declaration() -> dict[str, Any]:
    return json.loads(WORKSPACE_JSON.read_text("utf-8"))


def area_keys() -> tuple[str, ...]:
    """Every area's key, in the file's order."""
    return tuple(_declaration()["areas"])


def area_target(key: str) -> str | None:
    """The kind of object a token of this area may be narrowed to — ``club``, ``event``,
    ``series`` — or ``None`` (the file's ``target``)."""
    return _declaration()["areas"].get(key, {}).get("target")


def _route(text: str) -> tuple[str, str]:
    method, _, path = text.partition(" ")
    return method.upper(), path.split("?", 1)[0]


def _section_routes(ref: str) -> set[tuple[str, str]]:
    kind, _, group_key = ref.partition("/")
    routes: set[tuple[str, str]] = set()
    for group in _declaration()["kinds"][kind]:
        if group_key and group["key"] != group_key:
            continue
        for rule in group["sections"].values():
            for text in rule.get("routes", []):
                routes.add(_route(text))
            for part in rule.get("parts", []):
                routes.update(_route(text) for text in part.get("routes", []))
    return routes


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix.rstrip("/") + "/")


def area_operations(spec: dict[str, Any], reachable: set[str]) -> dict[str, frozenset[str]]:
    """Each area's operation ids, of the ``reachable`` ones of the OpenAPI ``spec``."""
    operations = [
        (method.upper(), path, operation["operationId"])
        for path, item in spec["paths"].items()
        for method, operation in item.items()
        if operation.get("operationId") in reachable
    ]
    areas = {}
    for key, rule in _declaration()["areas"].items():
        routes = set().union(*(_section_routes(ref) for ref in rule.get("sections", [])))
        prefixes = []
        for entry in rule.get("paths", []):
            if entry.split(" ", 1)[0] in _METHODS:
                routes.add(_route(entry))
            else:
                prefixes.append(entry)
        areas[key] = frozenset(
            op
            for method, path, op in operations
            if (method, path) in routes or any(_under(path, p) for p in prefixes)
        )
    return areas
