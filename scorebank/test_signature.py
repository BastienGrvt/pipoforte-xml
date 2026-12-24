from scorebank import signature


def note(step, octave, duration=1, staff=1, extra=""):
    return (
        f"<note>{extra}<pitch><step>{step}</step><octave>{octave}</octave></pitch>"
        f"<duration>{duration}</duration><staff>{staff}</staff></note>"
    )


def score(*measures):
    head = (
        "<attributes><divisions>1</divisions><staves>2</staves>"
        '<clef number="1"><sign>G</sign><line>2</line></clef>'
        '<clef number="2"><sign>F</sign><line>4</line></clef></attributes>'
    )
    body = "".join(f"<measure>{head if i == 0 else ''}{m}</measure>" for i, m in enumerate(measures))
    return f"<score-partwise><part>{body}</part></score-partwise>".encode()


BACK = "<backup><duration>2</duration></backup>"


def read(*measures):
    return signature.measures(score(*measures))


def test_bottom_line_is_one_and_hands_share_a_column():
    columns, staves = read(note("E", 4) + note("F", 5) + BACK + note("G", 2, 2, 2))
    assert staves == 2
    assert columns == [[[(0, 1), (1, 1)], [(0, 9)]]]


def test_chord_voices_unison_and_hidden_notes():
    chord = note("E", 4, 2) + note("G", 4, 2, extra="<chord/>")
    hidden = note("C", 5, 2).replace("<note>", '<note print-object="no">')
    columns, _ = read(chord + BACK + note("G", 4, 2) + BACK + hidden)
    assert columns == [[[(0, 1), (0, 3)]]]


def test_clef_change_counts_from_its_time_even_when_written_later():
    change = '<attributes><clef number="2"><sign>G</sign><line>2</line></clef></attributes>'
    first_voice = note("C", 4, 1, 2) + note("E", 4, 1, 2)
    # the change comes after a backup, at the second beat
    columns, _ = read(first_voice + "<backup><duration>1</duration></backup>" + change + note("E", 5), note("E", 4, 1, 2))
    assert columns == [[[(1, 11)], [(0, 8), (1, 1)]], [[(1, 1)]]]


def test_ottava_is_printed_an_octave_lower_until_its_end():
    def shift(kind):
        return f'<direction><direction-type><octave-shift type="{kind}" size="8"/></direction-type><staff>1</staff></direction>'

    columns, _ = read(shift("down") + note("E", 5) + shift("stop") + note("E", 5))
    assert columns == [[[(0, 1)], [(0, 8)]]]


def test_grace_notes_are_left_out():
    grace = note("A", 5, 0, extra="<grace/>").replace("<duration>0</duration>", "")
    columns, _ = read(grace + note("E", 4))
    assert columns == [[[(0, 1)]]]


def test_encoding_round_trip():
    columns = [[[(0, 1), (0, 5), (1, -14)], [(2, 27)]], [], [[(1, 3)]]]
    data = signature.encode(columns)
    assert signature.decode(data) == columns
    assert len(data) == 5 + 3
