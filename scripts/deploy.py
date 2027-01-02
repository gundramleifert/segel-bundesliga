#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["typer>=0.12"]
# ///
"""Deploy deutsche-segelliga.de: a release candidate on staging, then the release on prod.

    scripts/deploy.py status              # what prod and staging run, what staging passed
    scripts/deploy.py staging 1.2.0       # tag v1.2.0-rc.N on main, run it on a copy of prod
    scripts/deploy.py prod                # tag v1.2.0 on the commit staging passed, deploy it
    scripts/deploy.py logs staging api    # the last lines of a service's log

Runs on your machine; the server does the work in deploy/compose/deploy.sh, which refuses
production for anything staging has not passed. docs/deploy-server.md § Our server.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

HOST = os.environ.get("SBL_DEPLOY_HOST", "sbl@178.104.43.254")
STAGING_DIR = "~/sbl-staging"  # where the server fetches tags and reads deploy.sh from
SITES = {
    "prod": "https://deutsche-segelliga.de",
    "staging": "https://staging.deutsche-segelliga.de",
}
DIRS = {"prod": "~/sbl", "staging": "~/sbl-staging"}
ROOT = Path(__file__).resolve().parent.parent
VERSION = re.compile(r"^v?(\d+\.\d+\.\d+)$")
RC = re.compile(r"^(v\d+\.\d+\.\d+)-rc\.(\d+)$")

app = typer.Typer(help=__doc__.split("\n")[0], no_args_is_help=True, add_completion=False)


def fail(message: str) -> None:
    typer.secho(f"deploy: {message}", fg=typer.colors.RED, err=True)
    raise typer.Exit(1)


def step(message: str) -> None:
    typer.secho(f"\n== {message}", fg=typer.colors.CYAN, bold=True)


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if result.returncode:
        fail(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout.strip()


def remote(script: str, *, capture: bool = False) -> str:
    """Run a bash script on the server as `sbl`; its output streams unless captured."""
    result = subprocess.run(
        ["ssh", "-o", "BatchMode=yes", HOST, "bash -s"],
        input=script,
        text=True,
        capture_output=capture,
    )
    if result.returncode:
        detail = f" — {result.stderr.strip()}" if capture else ""
        fail(f"on {HOST}: exit {result.returncode}{detail}")
    return result.stdout.strip() if capture else ""


def server_deploy(*args: str, ref: str) -> None:
    """Run deploy.sh as it is in `ref` — not the copy in a clone it is about to check out."""
    command = " ".join(shlex.quote(a) for a in args)
    remote(
        f"""set -euo pipefail
git -C {STAGING_DIR} fetch -q --tags --force origin
script=$(mktemp); trap 'rm -f "$script"' EXIT
git -C {STAGING_DIR} show {shlex.quote(ref)}:deploy/compose/deploy.sh > "$script"
bash "$script" {command}
"""
    )


def pushed_main() -> str:
    """The commit to tag: HEAD, on main, exactly what origin has."""
    git("fetch", "-q", "--tags", "--force", "origin")
    if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
        fail("not on main")
    head = git("rev-parse", "HEAD")
    if head != git("rev-parse", "origin/main"):
        fail("HEAD is not origin/main — push (or pull) first: a tag names what origin has")
    return head


def required_checks() -> set[str]:
    """The checks a release waits for: ``check`` and every e2e shard by name, as the CI
    workflow names them (``e2e (1/4)`` … ``e2e (4/4)``) — read from the workflow, so a
    fifth shard is waited for too (REVIEW_2027-01 T.5)."""
    workflow = (ROOT / ".github" / "workflows" / "check.yml").read_text("utf-8")
    shards = re.search(r"^\s*shard:\s*\[([\d,\s]+)\]", workflow, re.M)
    if shards is None:
        raise SystemExit("no e2e shard matrix in .github/workflows/check.yml")
    numbers = [int(n) for n in shards.group(1).replace(" ", "").split(",") if n]
    return {"check", *(f"e2e ({n}/{len(numbers)})" for n in numbers)}


def verdict_of(runs: list[dict], required: set[str]) -> str | None:
    """What GitHub's check runs on a commit say: ``green`` when the latest run of every
    required check passed, ``red`` when one failed, ``none`` when one is missing and
    nothing runs that could still start it, ``None`` while one still runs. A check re-run
    counts by its latest attempt."""
    latest: dict[str, dict] = {}
    for run in runs:
        name = run["name"]
        if name in required and (name not in latest or run["id"] > latest[name]["id"]):
            latest[name] = run
    if any(run["status"] != "completed" for run in latest.values()):
        return None
    if set(latest) != required:
        return "none"
    if all(run["conclusion"] == "success" for run in latest.values()):
        return "green"
    return "red"


def ci_verdict(commit: str, *, wait_minutes: int = 20) -> str:
    """``green`` when GitHub's checks on ``commit`` — ``check`` and every ``e2e`` shard,
    each by name (:func:`required_checks`) — all passed; while any still runs, waited for
    (up to ``wait_minutes``: CI is faster than running the suite again here); else what
    was found (``red``, ``none``, ``no gh`` …)."""
    import json
    import time

    required = required_checks()
    deadline = time.monotonic() + wait_minutes * 60
    while True:
        try:
            answer = subprocess.run(
                ["gh", "api", f"repos/{{owner}}/{{repo}}/commits/{commit}/check-runs?per_page=100"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        except (OSError, subprocess.CalledProcessError):
            return "no answer from GitHub"
        verdict = verdict_of(json.loads(answer)["check_runs"], required)
        if verdict is not None:
            return verdict
        if time.monotonic() > deadline:
            return "still running"
        step("CI still running on this commit — waiting for it")
        time.sleep(30)


@app.command()
def status() -> None:
    """What prod and staging run (tag, image, migration) and what staging last passed."""
    server_deploy("status", ref="origin/main")


@app.command()
def staging(
    version: Annotated[str, typer.Argument(help="The release it is a candidate for: 1.2.0.")],
    check: Annotated[bool, typer.Option(help="Run scripts/check.sh first.")] = True,
) -> None:
    """Tag the next vX.Y.Z-rc.N on main and run it on staging, on a fresh copy of prod."""
    match = VERSION.match(version)
    if not match:
        fail(f"a version is X.Y.Z, not {version!r}")
    release = f"v{match[1]}"
    commit = pushed_main()
    if git("tag", "-l", release):
        fail(f"{release} is released already — pick the next version")
    numbers = [int(m[2]) for t in git("tag", "-l", f"{release}-rc.*").split() if (m := RC.match(t))]
    tag = f"{release}-rc.{max(numbers, default=0) + 1}"

    if check:
        verdict = ci_verdict(commit)
        if verdict == "green":
            # CI ran check.sh and the whole browser suite on exactly this commit — the same
            # list (check.yml), where nobody can skip it; running it again here cost 10-15
            # minutes a deploy for nothing (decided 2026-12-31).
            step(f"CI is green on {commit[:7]} (check, e2e) — scripts/check.sh not run again")
        else:
            step(f"scripts/check.sh (CI on {commit[:7]}: {verdict})")
            # --reuse: a green run of this very tree (check.sh's stamp in .git/) is not run
            # again — check.sh says so; anything changed since, and it runs in full.
            if subprocess.run([str(ROOT / "scripts" / "check.sh"), "--reuse"], cwd=ROOT).returncode:
                fail("checks are red — nothing tagged")

    step(f"{tag} on {commit[:7]}")
    git("tag", "-a", tag, "-m", f"Release candidate {tag}", commit)
    git("push", "-q", "origin", tag)
    step(f"staging: {tag}")
    server_deploy("staging", tag, ref=tag)
    walk_journeys(tag, commit)
    done = f"\nTry it on {SITES['staging']}, then: scripts/deploy.py prod"
    typer.secho(done, fg=typer.colors.GREEN)


def walk_journeys(rc: str, commit: str) -> None:
    """The journeys, walked on staging, before production (decided 2026-12-03): the real
    site on a copy of production, signing in with the mailed codes. Walked right after
    staging is deployed (2026-12-22), so `prod` finds them recorded and walks nothing again.
    Walked with the specs of the commit staging runs, so a newer checkout cannot pass or
    fail for code staging does not have. Green, it is recorded on the server, where
    deploy.sh prod asks for it."""
    if remote("cat ~/staging-journeys-passed 2>/dev/null || true", capture=True) == rc:
        return
    if git("diff", "--name-only", commit, "HEAD", "--", "e2e", "playwright.config.ts"):
        fail(f"the walks here differ from {rc}'s — check out {commit[:7]} (or stage again)")
    step(f"journeys on staging ({rc})")
    walked = subprocess.run(
        [str(ROOT / "scripts" / "staging-journeys.sh")],
        cwd=ROOT,
        env={**os.environ, "STAGING_WORKERS": os.environ.get("STAGING_WORKERS", "3")},
    )
    if walked.returncode:
        fail(f"journeys on staging are red — {rc} not released")
    remote(f"echo {shlex.quote(rc)} > ~/staging-journeys-passed")


@app.command()
def prod() -> None:
    """Release what staging passed: tag vX.Y.Z on its commit and deploy staging's images.
    No question asked: typing ``prod`` is the decision (decided by the owner 2026-12-31 —
    a prompt only broke a run nobody sat at)."""
    git("fetch", "-q", "--tags", "--force", "origin")
    passed = remote("cat ~/staging-passed 2>/dev/null || true", capture=True).split()
    if len(passed) != 3 or not RC.match(passed[0]):
        fail("staging has passed nothing — scripts/deploy.py staging X.Y.Z first")
    rc, commit, revision = passed
    release = RC.match(rc)[1]
    existing = git("tag", "-l", release)
    if existing and git("rev-parse", f"{release}^{{commit}}") != commit:
        fail(f"{release} exists on another commit — stage the next version")

    typer.echo(f"{rc} passed staging: {git('log', '--oneline', '-1', commit)}")
    typer.echo(f"migration {revision}; production becomes {release}")

    # Walked at `deploy.py staging` since 2026-12-22; walked here only for an rc staged
    # before that, or whose walk was red or cut short.
    walk_journeys(rc, commit)

    if not existing:
        step(f"{release} on {commit[:7]}")
        git("tag", "-a", release, "-m", f"Release {release} ({rc} passed staging)", commit)
        git("push", "-q", "origin", release)
    step(f"prod: {release}")
    server_deploy("prod", release, ref=release)
    typer.secho(f"\n{SITES['prod']} runs {release}", fg=typer.colors.GREEN)


@app.command()
def logs(
    where: Annotated[str, typer.Argument(help="prod or staging.")],
    service: Annotated[str, typer.Argument(help="api, web, db, storage or db-setup.")] = "api",
    lines: Annotated[int, typer.Option("--lines", "-n")] = 100,
) -> None:
    """The last lines of one service's log."""
    if where not in DIRS:
        fail("prod or staging")
    dir = DIRS[where]
    remote(
        f"cd {dir} && SECRETS=$PWD/deploy/compose/{where}.sops.env "
        f"deploy/compose/compose.sh logs --no-log-prefix --tail {lines} {shlex.quote(service)}"
    )


if __name__ == "__main__":
    sys.exit(app())
