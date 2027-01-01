"""Review 7.5: `app/services/contexts.py` collects the to-dos; the domain services answer
them. The tables another service owns are not queried here — a new to-do about them is a
function of that service, called from `my_space`."""

import ast
from pathlib import Path

import app.services.contexts as contexts

#: Tables whose questions belong to another service: the DPA (`dpa.not_accepted`), payment
#: runs (`payments.open_runs_by_club`), a person's documents (`personal.expired_documents`).
OWNED_ELSEWHERE = {"ClubDpa", "Payment", "PaymentRun", "PersonalDocument"}


def test_contexts_asks_the_services_instead_of_their_tables():
    tree = ast.parse(Path(contexts.__file__).read_text("utf-8"))
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "app.models"
        for alias in node.names
    }
    assert not imported & OWNED_ELSEWHERE, imported & OWNED_ELSEWHERE
