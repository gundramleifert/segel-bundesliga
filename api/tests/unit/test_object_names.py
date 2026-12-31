"""Story S-11: the tolerant comparison behind the MCP name check — the name an assistant
gives for an object against the names the object goes by."""

import pytest

from app.services.object_names import matches

ACT = ("Spieltag 3 · Warnemünde 2027", "spieltag-3-warnemuende-2027")
CLUB = ("Kieler Yacht-Club e. V.", "KYC", "kyc")


@pytest.mark.parametrize(
    "given",
    [
        "Spieltag 3 · Warnemünde 2027",
        "spieltag 3 warnemünde 2027",
        "SPIELTAG 3 - WARNEMUENDE 2027",
        "Spieltag 3, Warnemunde 2027",
        "spieltag-3-warnemuende-2027",
        "  Spieltag   3 Warnemünde 2027 ",
    ],
)
def test_the_full_name_in_any_spelling_matches(given):
    """S-11: case, accents, umlaut spellings, spaces and punctuation do not count."""
    assert matches(given, ACT)


@pytest.mark.parametrize("given", ["Warnemünde", "warnemuende", "Warnemunde 2027", "Spieltag 3"])
def test_a_part_of_four_characters_with_a_letter_matches(given):
    """S-11: any part of the name, at least four characters with a letter in it."""
    assert matches(given, ACT)


@pytest.mark.parametrize(
    "given",
    ["Kiel 2027", "2027", "Spi", "", "   ", "·", "Spieltag 4 · Warnemünde 2027", "Rostock"],
)
def test_anything_else_is_a_mismatch(given):
    """S-11: another name, a bare number, a too short part or nothing is refused."""
    assert not matches(given, ACT)


@pytest.mark.parametrize(
    "given", ["Kieler Yacht-Club", "kieler yacht club e.V.", "KIELER YACHT-CLUB EV", "kyc", "KYC"]
)
def test_a_club_by_its_name_without_the_legal_form_or_its_short_name(given):
    """S-11: a club's "e. V." does not count; its short name matches."""
    assert matches(given, CLUB)


def test_the_legal_form_alone_is_nothing():
    assert not matches("e. V.", CLUB)
    assert not matches("Norddeutscher Regatta Verein", CLUB)


def test_eszett_and_its_spelling():
    assert matches("Grossenbrode", ("Großenbrode Cup",))
    assert matches("großenbrode cup", ("Grossenbrode Cup",))


def test_a_person_first_last_or_last_first():
    names = ("Anna Müller", "Müller Anna")
    assert matches("Müller, Anna", names)
    assert matches("anna mueller", names)
    assert not matches("Anna Meier", names)
