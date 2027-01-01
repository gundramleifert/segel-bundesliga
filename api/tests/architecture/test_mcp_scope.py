"""Story S-11 (review B.14): narrowing a token to one object is derived from argument
names (``app/services/token_scope.py::LIES_IN``). So that a new argument of another name
cannot slip past unnarrowed, every id a writing operation reachable over MCP takes is
either placed (``LIES_IN``) or declared, per operation, as placing nothing, with its
reason (``NOT_PLACING``). The list is a ratchet: an entry no longer true fails too."""

from __future__ import annotations

from app import mcp
from app.main import app
from app.services import token_scope
from app.services.token_scope import LIES_IN, NOT_PLACING

READING = {"GET", "HEAD"}


def _ids_of_writes() -> set[tuple[str, str]]:
    spec = app.openapi()
    reachable = frozenset(mcp.reachable(spec))
    found = set()
    for item in spec["paths"].values():
        for method, operation in item.items():
            name = operation.get("operationId")
            if name not in reachable or method.upper() in READING:
                continue
            arguments = [p["name"] for p in operation.get("parameters", [])]
            arguments += list(token_scope._body_schema(spec, operation).get("properties", {}))
            found |= {
                (name, argument)
                for argument in arguments
                if argument.endswith(("_id", "_ids")) or argument == "id"
            }
    return found


def test_every_id_of_a_write_is_placed_or_declared():
    """S-11: no writing operation takes an id the narrowing does not know about."""
    unplaced = {(op, arg) for op, arg in _ids_of_writes() if arg not in LIES_IN}
    assert unplaced - set(NOT_PLACING) == set(), "place it in LIES_IN or declare it"
    assert set(NOT_PLACING) - unplaced == set(), "declared, but no longer unplaced"


def test_each_declaration_gives_its_reason():
    assert all(reason.strip() for reason in NOT_PLACING.values())
