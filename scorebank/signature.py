"""The signature of a score: where its noteheads sit on the staves, in reading order.

Only what a photo shows before any recognition: for each moment, the set of (staff, position)
of its noteheads. No duration, accidental, key or clef. Position 1 is the bottom line of the
staff, 2 the space above it, as homr counts them.

One byte per notehead:
  bits 0-6  staff * 42 + (position + 14), staff 0 at the top, positions -14..27 (clipped)
  bit 7     set on the first notehead of a column (notes printed one above the other)
A byte 126 opens every measure, so a match gives measure numbers.
"""

from __future__ import annotations

import io
import zipfile

from lxml import etree

FORMAT = 1
POSITIONS = 42
LOWEST = -14
MAX_STAVES = 3
MEASURE = 126
FIRST = 0x80

STEPS = {"C": 0, "D": 1, "E": 2, "F": 3, "G": 4, "A": 5, "B": 6}
# diatonic number (octave * 7 + step) of the note each clef sign names
CLEFS = {"G": 32, "F": 24, "C": 28}
DEFAULT_LINE = {"G": 2, "F": 4, "C": 3}


class Unsupported(Exception):
    """A score the bank leaves out; the message says why."""


def read_mxl(data: bytes) -> bytes:
    if not data.startswith(b"PK"):
        return data
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        if "META-INF/container.xml" in names:
            box = etree.fromstring(z.read("META-INF/container.xml"))
            for root in box.iter("{*}rootfile"):
                path = root.get("full-path")
                if path in names:
                    return z.read(path)
        for name in names:
            if name.endswith((".xml", ".musicxml")) and not name.startswith("META-INF"):
                return z.read(name)
    raise Unsupported("no score in the archive")


def _latest(events, when, default):
    """Value of the last event at or before `when`; events are sorted by time."""
    value = default
    for time, v in events:
        if time > when:
            break
        value = v
    return value


def measures(xml: bytes) -> tuple[list[list[list[tuple[int, int]]]], int]:
    """Columns of each measure, as sorted lists of (staff, position), and the number of staves."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=True)
    root = etree.fromstring(xml, parser)
    if etree.QName(root).localname != "score-partwise":
        raise Unsupported("not partwise")

    columns: dict[tuple[int, int], set[tuple[int, int]]] = {}
    first_staff = 0
    count = 0
    for part in root.iterfind("part"):
        staves = 1
        clefs: dict[int, list] = {}
        shifts: dict[int, list] = {}
        notes = []
        divisions = 1
        for m, measure in enumerate(part.iterfind("measure")):
            count = max(count, m + 1)
            cursor = 0
            onset = 0
            for e in measure:
                tag = e.tag
                if tag == "note":
                    duration = int(float(e.findtext("duration") or 0))
                    if e.find("grace") is not None:
                        continue
                    if e.find("chord") is None:
                        onset = cursor
                        cursor += duration
                    pitch = e.find("pitch")
                    if pitch is None or e.get("print-object") == "no" or e.find("cue") is not None:
                        continue
                    diatonic = int(pitch.findtext("octave")) * 7 + STEPS[pitch.findtext("step")]
                    staff = int(e.findtext("staff") or 1)
                    staves = max(staves, staff)
                    notes.append((staff, (m, round(960 * onset / divisions)), diatonic))
                elif tag == "backup":
                    cursor -= int(float(e.findtext("duration") or 0))
                elif tag == "forward":
                    cursor += int(float(e.findtext("duration") or 0))
                elif tag == "attributes":
                    divisions = int(float(e.findtext("divisions") or divisions)) or 1
                    staves = max(staves, int(e.findtext("staves") or 1))
                    for clef in e.iterfind("clef"):
                        sign = clef.findtext("sign")
                        if sign not in CLEFS:
                            raise Unsupported("clef " + str(sign))
                        line = int(clef.findtext("line") or DEFAULT_LINE[sign])
                        octave = int(clef.findtext("clef-octave-change") or 0)
                        # diatonic number of position 1, the bottom line
                        bottom = CLEFS[sign] + 7 * octave - 2 * (line - 1)
                        when = (m, round(960 * cursor / divisions))
                        clefs.setdefault(int(clef.get("number") or 1), []).append((when, bottom))
                elif tag == "direction":
                    for shift in e.iterfind("direction-type/octave-shift"):
                        steps = 7 * ((int(shift.get("size") or 8) - 1) // 7)
                        # "down": the notes are printed lower than they sound (8va)
                        value = {"down": -steps, "up": steps}.get(shift.get("type"), 0)
                        when = (m, round(960 * cursor / divisions))
                        shifts.setdefault(int(e.findtext("staff") or 1), []).append((when, value))
        if first_staff + staves > MAX_STAVES:
            raise Unsupported("more than %d staves" % MAX_STAVES)
        for events in (*clefs.values(), *shifts.values()):
            events.sort(key=lambda event: event[0])
        for staff, when, diatonic in notes:
            bottom = _latest(clefs.get(staff, ()), when, CLEFS["G"] - 2)
            shown = diatonic + _latest(shifts.get(staff, ()), when, 0)
            position = min(max(shown - bottom + 1, LOWEST), LOWEST + POSITIONS - 1)
            columns.setdefault(when, set()).add((first_staff + staff - 1, position))
        first_staff += staves

    result: list[list[list[tuple[int, int]]]] = [[] for _ in range(count)]
    for (m, _), column in sorted(columns.items()):
        result[m].append(sorted(column))
    return result, first_staff


def encode(score: list[list[list[tuple[int, int]]]]) -> bytes:
    out = bytearray()
    for measure in score:
        out.append(MEASURE)
        for column in measure:
            for i, (staff, position) in enumerate(column):
                out.append((0 if i else FIRST) | (staff * POSITIONS + position - LOWEST))
    return bytes(out)


def decode(data: bytes) -> list[list[list[tuple[int, int]]]]:
    score: list = []
    for byte in data:
        if byte == MEASURE:
            score.append([])
            continue
        if byte & FIRST:
            score[-1].append([])
        staff, row = divmod(byte & 0x7F, POSITIONS)
        score[-1][-1].append((staff, row + LOWEST))
    return score
