from scorebank.publish_filter import allowed


def entry(title, composer=None):
    return {"title": title, "composer": composer}


def test_old_composers_pass_whatever_the_spelling():
    assert allowed(entry("Prélude", "Frédéric Chopin"))
    assert allowed(entry("Clair de lune - DEBUSSY"))
    assert allowed(entry("Für Elise"))
    assert allowed(entry("Chant du voyageur", "P. Tchaïkovsky"))


def test_recent_or_unknown_music_does_not():
    assert not allowed(entry("Light of the Seven", "Ramin Djawadi"))
    assert not allowed(entry("Fix You", "Coldplay"))
    assert not allowed(entry("Rhapsody in the field", None))
    assert not allowed(entry(None, None))
