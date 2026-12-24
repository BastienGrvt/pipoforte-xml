"""The metadata rules on the tricky entries of the bank."""

import pytest

from scorebank.metadata import OVERRIDES, clean, rules


@pytest.mark.parametrize(
    "entry, title, composer, opus",
    [
        (
            {"title": "BWV 876: The Well-tempered Clavier Book II - VII (A = 415 Hz) - Harpsichord sound", "composer": "J. S. Bach"},
            "The Well-tempered Clavier Book II - VII",
            "Johann Sebastian Bach",
            "BWV 876",
        ),
        (
            {"title": "Frédéric Chopin: Étude in C minor Op.10 No.12 Revolutionary", "composer": "Frédéric Chopin"},
            "Étude in C minor No. 12 Revolutionary",
            "Frédéric Chopin",
            "Op. 10 No. 12",
        ),
        (
            {"title": "Minuet in G (BWV Anh. 114)", "composer": "Johann Sebastian Bach (1685 - 1750)"},
            "Minuet in G",
            "Christian Petzold",
            "BWV Anh. 114",
        ),
        ({"title": "Für Elise", "composer": "L.v.Beethoven"}, "Für Elise", "Ludwig van Beethoven", "WoO 59"),
        (
            {"title": "Variations on a Theme of Chopin", "composer": "Carl Czerny(1791-1857)"},
            "Variations on a Theme of Chopin",
            "Carl Czerny",
            None,
        ),
        ({"title": "Sonata in D (K160)", "composer": "Domenico SCARLATTI(1685-1757)"}, "Sonata in D", "Domenico Scarlatti", "K. 160"),
        ({"title": "Minuet in F", "composer": "Leopold Mozart"}, "Minuet in F", "Leopold Mozart", None),
    ],
)
def test_rules(entry, title, composer, opus):
    assert rules(entry) == {"title": title, "composer": composer, "opus": opus, "exclude": None}


def test_unknown_composer_is_left_out():
    assert rules({"title": "Waterfall", "composer": "Haydn Miller"})["exclude"] == "uncertain author"


def test_title_is_never_empty():
    assert clean({"title": "7", "composer": "Mozart"})["title"] == "7"


def test_override_wins():
    identifier, override = next((i, o) for i, o in OVERRIDES.items() if "composer" in o)
    assert clean({"id": identifier, "title": "Anything"})["composer"] == override["composer"]


def test_lost_flat_signs_and_loose_full_stops():
    assert clean({"id": "x", "title": "W. A. Mozart Allegro in Bâ Major K3.", "composer": "W. A. Mozart"})["title"] == "Allegro in B♭ Major"
    assert clean({"id": "x", "title": "DUETTO No. 3 BWV 804.", "composer": "Johann Sebastian Bach"})["title"] == "Duetto No. 3"
    swan = clean({"id": "x", "title": "Swan Lake Theme - Tchaikovsky", "composer": "Pyotr Ilyich Tchaikovsky"})
    assert (swan["title"], swan["composer"]) == ("Swan Lake Theme", "Piotr Ilitch Tchaïkovski")
    wagner = clean({"id": "x", "title": "Elegy for Piano in Ab Major. WWV 93. Richard Wagner", "composer": "Richard Wagner"})
    assert wagner["opus"] == "WWV 93"
