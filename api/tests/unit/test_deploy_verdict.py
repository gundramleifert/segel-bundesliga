"""REVIEW_2027-01 T.5: a release waits for ``check`` and every e2e shard by name — a
partial set of shards is not green (``scripts/deploy.py`` ``verdict_of``)."""

import importlib.util
import re
import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[3]


def _deploy():
    sys.modules.setdefault("typer", MagicMock())  # the script's CLI; not what is tested
    spec = importlib.util.spec_from_file_location("deploy", ROOT / "scripts" / "deploy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deploy = _deploy()
REQUIRED = deploy.required_checks()


def _run(name, conclusion="success", status="completed", id=1):
    return {"name": name, "status": status, "conclusion": conclusion, "id": id}


def test_the_required_checks_are_the_workflow_s_shards():
    workflow = (ROOT / ".github" / "workflows" / "check.yml").read_text("utf-8")
    total = re.search(r"name: e2e \(\$\{\{ matrix.shard \}\}/(\d+)\)", workflow).group(1)
    assert REQUIRED == {"check", *(f"e2e ({n}/{total})" for n in range(1, int(total) + 1))}


def test_every_shard_green_is_green():
    runs = [_run(name) for name in REQUIRED]
    assert deploy.verdict_of(runs, REQUIRED) == "green"


def test_a_missing_shard_is_not_green():
    runs = [_run(name) for name in sorted(REQUIRED)[:-1]]
    assert deploy.verdict_of(runs, REQUIRED) == "none"


def test_a_failed_shard_is_red_a_running_one_waits_a_rerun_counts_last():
    names = sorted(REQUIRED)
    runs = [_run(name) for name in names[1:]] + [_run(names[0], "failure")]
    assert deploy.verdict_of(runs, REQUIRED) == "red"
    runs.append(_run(names[0], None, "in_progress", id=2))
    assert deploy.verdict_of(runs, REQUIRED) is None
    runs[-1] = _run(names[0], "success", id=2)
    assert deploy.verdict_of(runs, REQUIRED) == "green"
