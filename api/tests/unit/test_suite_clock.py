"""The suite runs on the seed's calendar, not the wall clock's (tests/conftest.py::TODAY)."""

from datetime import date

from conftest import TODAY

from app import practice


def test_the_suite_s_today_lies_in_the_practice_season_s_year():
    """On 2027-01-01 the wall clock left the seed's year and ten stories went red: the
    current season is read from the clock. Moving the practice season moves the pin."""
    assert date.today().year == TODAY.year == practice.YEAR
