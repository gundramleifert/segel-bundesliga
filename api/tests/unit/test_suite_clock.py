"""The suite runs on the seed's calendar, not the wall clock's (tests/conftest.py::TODAY)."""

from datetime import date
from pathlib import Path

from conftest import TODAY

from app import practice


def test_the_suite_s_today_lies_in_the_practice_season_s_year():
    """On 2027-01-01 the wall clock left the seed's year and ten stories went red: the
    current season is read from the clock. Moving the practice season moves the pin."""
    assert date.today().year == TODAY.year == practice.YEAR


def test_the_browser_suite_runs_on_the_same_day():
    """The e2e stack (scripts/dev-stack.sh) and its browsers (e2e/fixtures.ts) read "this
    year" from their clocks too; on 2027-01-01 the browser suite went red the same way."""
    root = Path(__file__).resolve().parents[3]
    moment = TODAY.strftime("%Y-%m-%dT%H:%M:%SZ")
    assert f'E2E_TODAY="${{E2E_TODAY:-{moment}}}"' in (root / "scripts/dev-stack.sh").read_text()
    assert f'process.env.E2E_TODAY ?? "{moment}"' in (root / "e2e/fixtures.ts").read_text()
