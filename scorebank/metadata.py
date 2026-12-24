"""Title, composer and opus of a score, cleaned from what MuseScore users typed, and the scores to leave out."""

from __future__ import annotations

import json
import re
from pathlib import Path

try:
    from .publish_filter import plain
except ImportError:
    from publish_filter import plain

HERE = Path(__file__).parent


def _lines(name: str) -> list[str]:
    lines = (HERE / name).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


PEOPLE = [(name, re.compile("|".join(rules))) for name, *rules in (line.split(" ; ") for line in _lines("people.txt"))]
OVERRIDES = {o["id"]: o for o in map(json.loads, _lines("overrides.jsonl"))} if (HERE / "overrides.jsonl").exists() else {}


def people_in(text: str | None) -> list[str]:
    """Composers named in a text, in order of appearance."""
    text = plain(text)
    found: list[tuple[int, int, int, str]] = []
    for rank, (name, rule) in enumerate(PEOPLE):
        found += [(m.start(), rank, m.end(), name) for m in rule.finditer(text)]
    names: list[str] = []
    end = 0
    for start, _, stop, name in sorted(found):
        if start >= end:
            end = stop
            if name not in names:
                names.append(name)
    return names


# Pieces long printed under J. S. Bach's name, known by their number in the Bach catalogue.
ATTRIBUTED = {"Christian Petzold": r"114|115", "Carl Philipp Emanuel Bach": r"122|123|124|125"}


def composer_of(entry: dict) -> str | None:
    text = " ".join(str(entry.get(key) or "") for key in ("title", "subtitle", "work", "page", "composer"))
    for name, numbers in ATTRIBUTED.items():
        if re.search(rf"bwv[\s._]*anh(?:ang|\.)?[\s._]*(?:{numbers})(?!\d)", text, re.I):
            return name
    for key in ("composer", "creator", "page", "title", "subtitle", "work"):
        if names := people_in(entry.get(key)):
            return names[0]
    return None


SUB = r"(?:\s*[,./:-]?\s*(?:(?:no|nr|num|number)(?![a-z])\.?|n[°º]\.?|n(?=\s?\d)|#|â)\s*(\d+))"
OPUS = re.compile(r"(?<![a-z])op(?:us|\.)?\s*:?\s*(posth(?:\.|umous|ume)?|\d+[a-z]?(?![a-z0-9]))(?:" + SUB + r"|/(\d+))?", re.I)
# catalogue: (pattern, composers it belongs to, or None for any)
CATALOGUES: list[tuple[str, str, tuple[str, ...] | None]] = [
    ("BWV Anh.", r"(?<![a-z])bwv[\s._]*anh(?:ang|\.)?[\s._]*(\d+)", None),
    ("BWV", r"(?<![a-z])bwv[\s._:-]*(\d+[a-z]?(?:/\d+)?)(?![a-z0-9])", None),
    ("BuxWV", r"(?<![a-z])buxwv[\s.]*(\d+)", None),
    ("HWV", r"(?<![a-z])hwv[\s.]*(\d+)", None),
    ("RV", r"(?<![a-z])rv[\s.]*(\d+)", ("Antonio Vivaldi", "Johann Sebastian Bach")),
    ("TWV", r"(?<![a-z])twv[\s.]*(\d+:[a-z]?\d+)", None),
    ("WoO", r"(?<![a-z])woo[\s.]*((?:anh\.?\s*)?\d+)", None),
    ("Hob.", r"(?<![a-z])hob[\s.:-]*([ivxl]+[a-z]?\s*[:/-]\s*\d+)", None),
    ("K.", r"(?<![a-z])(?:k\.?\s?v\.?|k\.|k(?=\s?\d))\s*(\d+[a-z]{0,3})(?![a-z0-9])", ("Wolfgang Amadeus Mozart", "Domenico Scarlatti")),
    ("D.", r"(?<![a-z])d\.?(?:v\.?)?\s?(\d{1,3}[a-z]?)(?![a-z0-9])", ("Franz Schubert",)),
    ("S.", r"(?<![a-z'])s\.\s?(\d{2,3}[a-z]?)(?![a-z0-9])", ("Franz Liszt",)),
    ("Wq.", r"(?<![a-z])wq\.?\s*(\d+(?:/\d+)?)", ("Carl Philipp Emanuel Bach",)),
    ("Z.", r"(?<![a-z])z\.?\s?(\d+)", ("Henry Purcell",)),
    ("L.", r"(?<![a-z'])l\.\s?(\d{1,3})(?![a-z0-9])", ("Claude Debussy",)),
    ("WWV", r"(?<![a-z])wwv[\s.]*(\d+)", ("Richard Wagner",)),
    ("FbWV", r"(?<![a-z])fbwv[\s.]*(\d+)", None),
    ("J.", r"(?<![a-z])j\.\s?(\d{1,3})(?![a-z0-9])", ("Carl Maria von Weber",)),
]
WELL_KNOWN = [
    ("Ludwig van Beethoven", r"\bfur elise\b|lettre a elise|para elisa|per elisa", "WoO 59"),
    ("Ludwig van Beethoven", r"moonlight|clair de lune|mondschein|claro de luna", "Op. 27 No. 2"),
    ("Ludwig van Beethoven", r"pathetique", "Op. 13"),
    ("Frédéric Chopin", r"minute waltz|valse minute", "Op. 64 No. 1"),
    ("Frédéric Chopin", r"raindrop|goutte d'eau", "Op. 28 No. 15"),
    ("Frédéric Chopin", r"(heroic|heroique) polonaise|polonaise (heroic|heroique)", "Op. 53"),
]
FIELDS = ("title", "subtitle", "work", "number", "page", "creator", "composer")


def _spaced(text: str) -> str:
    """"F.ChopinOp.9" is two words."""
    return re.sub(r"(?i)(chopin|beethoven|czerny)(?=op)", r"\1 ", text)


def _catalogue_numbers(text: str, composer: str | None) -> list[str]:
    found = []
    for label, pattern, owners in CATALOGUES:
        if owners is None or composer in owners:
            for m in re.finditer(pattern, text, re.I):
                number = m[1].lstrip("0") or "0"
                if label == "Hob.":
                    roman, piece = re.split(r"\s*[:/-]\s*", number)
                    number = f"{roman.upper()}:{piece}"
                found.append(f"{label} {re.sub('(?i)^anh[.]?', 'Anh. ', number).replace('  ', ' ')}")
    return found


def _brown_numbers(text: str, composer: str | None) -> list[str]:
    """Chopin's and Dvořák's B. numbers, used only when a piece has no opus number."""
    if composer not in ("Frédéric Chopin", "Antonín Dvořák"):
        return []
    return [f"B. {m[1]}" for m in re.finditer(r"(?<![a-z])B\.\s?(\d{1,3})(?!\d)", text)]


def _opus_numbers(text: str) -> list[str]:
    found = []
    for m in OPUS.finditer(text):
        if m[1].lower().startswith("posth"):
            found.append("Op. posth.")
        else:
            piece = m[2] or m[3]
            found.append(f"Op. {m[1].lower()}" + (f" No. {piece}" if piece else ""))
    return found


def opus_candidates(entry: dict, composer: str | None) -> list[str]:
    """Numbers written in the score, the catalogue ones first, the most trusted field first."""
    texts = [_spaced(str(entry.get(key) or "")) for key in FIELDS]
    catalogue = [n for text in texts for n in _catalogue_numbers(text, composer)]
    opus = [n for text in texts for n in _opus_numbers(text)]
    numbered = [n for n in opus if n != "Op. posth."]
    brown = [n for text in texts for n in _brown_numbers(text, composer)]
    return catalogue + numbered + brown + [n for n in opus if n == "Op. posth."]


def opus_of(entry: dict, composer: str | None) -> str | None:
    found = opus_candidates(entry, composer)
    if found:
        best = found[0]
        # "Op. 28" in one field, "Op. 28 No. 4" in another: keep the precise one.
        best = next((n for n in found if n.startswith(best + " No.")), best)
        # The preludes and études of Chopin are numbered inside their opus.
        if composer == "Frédéric Chopin" and best in ("Op. 10", "Op. 25", "Op. 28"):
            piece = re.search(r"\b(?:no|n[°º])\.?\s*(\d+)", str(entry.get("title") or ""), re.I)
            if piece:
                best += f" No. {piece[1]}"
        return best
    text = plain(" ".join(str(entry.get(key) or "") for key in ("title", "subtitle", "work", "page")))
    return next((opus for who, rule, opus in WELL_KNOWN if who == composer and re.search(rule, text)), None)


NOISE = (
    r"\{[^}]*\}|[\[(][^\])]*(?:\bhz\b|harpsichord|piano solo|solo piano|for piano\b|real audio|\bwip\b|public domain|"
    r"musescore|production|sound|original key|free|tutorial|\bhd\b|\bhq\b|accurate|updated|finished|\b1[6-9]\d\d\b)[^\])]*[\])]",
    r"\s*[-–|,]?\s*\b(?:harpsichord sound|real audio|piano solo|solo piano|for piano solo|for solo piano|WIP|"
    r"sheet music|public domain)\b",
    r"[\[(]\s*(?:piano)\s*[\])]",
    r"\bA\s*=\s*4\d\d\s*Hz\b",
)
FIRST_NAMES = (
    r"(?:(?:johan+n?|sebastian|ludwig|ludvig|van|von|fr[eé]d[eé]ric[k]?|fryderyk|fran[cç]ois|wolfgang|amadeus|franz|peter|"
    r"robert|felix|johannes|joseph|george?|friedrich|frideric|claude|achille|erik|eric|scott|carl|jean|baptiste|philippe|"
    r"henry|domenico|antonio|pyotr|piotr|ilyich|ilitch|modest[e]?|edvard|edward|alexander|gabriel|camille|georges|charles|"
    r"antonin|anton[ií]n|aleksandr|emanuel|j\.?\s?s\.?(?=\s)|max|giacomo|claudio|enrique|isaac|louis|jacques|jules|cornelius|friedrich|sergei|giuseppe|gioachino|richard|nikolai|gaetano|dietrich|georg|philipp|muzio|anton|[a-z]\.)[\s.-]*)*"
)
CATALOGUE_TEXT = [p for _, p, _ in CATALOGUES]


def _name_rule(composer: str) -> str:
    surname = composer.split()[-1]
    variants = {
        "Haendel": r"h(?:a|ä|ae)ndel", "Tchaïkovski": r"(?:p\.\s?i\.\s?)?ts?c?h?a[iïy]kovsk[iy]|tschaikowsk[iy]",
        "Moussorgski": r"mus+orgsk[iy]", "Rimski-Korsakov": r"rimsk[iy][- ]korsakov", "Scriabine": r"s[ck]r[iy]abin",
        "Dvořák": r"dvo[rř][aá]k",
        "Albéniz": r"alb[eé]niz", "Burgmüller": r"burgm(?:u|ü)ller", "Tárrega": r"t[aá]rrega", "Saint-Saëns": r"saint[- ]?sa[eë]ns", "Fauré": r"faur[eé]", "Mendelssohn": r"mendelssohn(?:[- ]bartholdy)?",
    }
    # "Variations on a theme of Chopin": the name belongs to the title there.
    kept = r"(?<!\bof )(?<!\bon )(?<!\bafter )(?<!\bde )(?<!\bsur )(?<!\bà )"
    reversed_names = r"(?:,?\s+(?:j\.\s?s\.|johann sebastian)(?![a-z])|\s+d\.(?=\s))?"
    return rf"{kept}\b{FIRST_NAMES}\b(?:{variants.get(surname, re.escape(surname))})\b{reversed_names}"


def _strip_numbers(text: str, composer: str | None) -> str:
    def keep_piece(m: re.Match) -> str:
        piece = m[2] or m[3]
        return f" No. {piece} " if piece else " "

    text = OPUS.sub(keep_piece, text)
    for _, pattern, owners in CATALOGUES:
        if owners is None or composer in owners:
            text = re.sub(pattern, " ", text, flags=re.I)
    if composer == "Domenico Scarlatti":  # Longo's number beside Kirkpatrick's
        text = re.sub(r"\s*[-–/]?\s*\bL\.?\s?\d+", " ", text)
    return text


ABBREVIATION = re.compile(r"(?:\.\.|\b(?:Esq|clar|mov|mvt|mvmt|op|no|arr|var|\w))\.$", re.I)


def _tidy(text: str) -> str:
    text = re.sub(r"[\[(]\s*[,;:./-]*\s*[\])]", " ", text)
    text = re.sub(r"\.(?:\s+\.)+", ".", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+([,;:)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    text = re.sub(r"([,;:.])(?:\s*[,;:])+", r"\1", text)
    text = re.sub(r"(?:\s+[-–|/]){2,}", " -", text)
    text = re.sub(r"^(?:[\s,;:./|–_-]|by\b|de\b(?=\s*$))+|(?:[\s,;:/|–_-]|\bby|\bfrom|\bde|\bin the)+$", "", text, flags=re.I)
    text = re.sub(r"\s+\.(?=\s|$)", "", text)
    if not ABBREVIATION.search(text):
        text = text.removesuffix(".")
    return text.strip()


def _calm(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 3 and sum(c.isupper() for c in letters) > 0.85 * len(letters):
        text = text.title()
        text = re.sub(r"\b(Ii|Iii|Iv|Vi|Vii|Viii|Ix|Xi|Xii)\b", lambda m: m[1].upper(), text)
        text = re.sub(r"(?<=[\s])(In|Of|The|A|From|And|For|On|No|De|La|Le)\b(?!\.)", lambda m: m[1].lower(), text)
    return text


def tidy_title(raw: str, composer: str | None) -> str:
    text = _spaced(raw.replace("\\'", "'").replace("_", " "))
    text = re.sub(r"\b([ABDEG])â[\u0080-\u00bf]*(?=\s)", r"\1♭", text)  # a flat sign lost to a wrong encoding
    for rule in NOISE:
        text = re.sub(rule, " ", text, flags=re.I)
    if composer:
        name = _name_rule(composer)
        text = re.sub(rf"[\[(][^\])]*{name}[^\])]*[\])]", " ", text, flags=re.I)
        text = re.sub(rf"(?:\bby\s+|\bde\s+|[-–|:,/]\s*)?{name}(?:'s\b)?(?:\s*\([\d\s–-]+\))?\s*[-–|:,]?", " - ", text, flags=re.I)
    text = _strip_numbers(text, composer)
    if composer in ("Frédéric Chopin", "Antonín Dvořák"):
        text = re.sub(r"(?<![a-z])B\.\s?\d{1,3}(?!\d)", " ", text)
    text = re.sub(r"(?:\s*-\s*)+$|^(?:\s*-\s*)+", "", _tidy(text))
    text = re.sub(r"\s-\s(?=No\. \d)", " ", _tidy(text))
    return _calm(text)


def meaningless(title: str) -> bool:
    return not re.search(r"[^\W\d_]{3}", title) or bool(re.search(r"score \d|[0-9a-f]{12}|^(?:no\. )?\d+$|^(?:example|untitled)$", title, re.I))


def title_of(entry: dict, composer: str | None) -> str | None:
    original = (entry.get("title") or "").strip()
    head = (entry.get("page") or "").split(" / ")[0]
    for raw in (original, entry.get("work") or "", head):
        if not meaningless(title := tidy_title(raw, composer)):
            return title[0].upper() + title[1:]
    return original or None


SUSPECT = re.compile(
    r"style of|in the style|homm?age|wannabe|inspir|tribute|parody|pastiche|remix|\brock\b|jazz|ragtime version|"
    r"\bpop\b|ost\b|soundtrack|theme from|\b(19[4-9]\d|20[0-2]\d)\b"
)


# Arrangers of the 20th century whose published transcriptions are still protected
PROTECTED_ARRANGERS = re.compile(
    r"pletn[eiy]+[vo]|cziffra|czriffa|rampal|stanford king|horowitz|volodos|wilhelm kempff|myra hess|grainger|"
    r"godowsky|kreisler|heifetz|rachmanin|siloti|cortot|busch\b|segovia|leroy anderson|hamelin",
    re.I,
)


def rules(entry: dict) -> dict:
    composer = composer_of(entry)
    exclude = None if composer else "uncertain author"
    if exclude is None and (arranger := PROTECTED_ARRANGERS.search(" / ".join(entry.get(field) or "" for field in FIELDS))):
        exclude = f"arrangement by a recent author ({arranger[0]})"
    return {"title": title_of(entry, composer), "composer": composer, "opus": opus_of(entry, composer), "exclude": exclude}


def clean(entry: dict) -> dict:
    """The rules, then what overrides.jsonl decided for this score."""
    override = OVERRIDES.get(entry.get("id"), {})
    result = rules(entry)
    result.update({key: value for key, value in override.items() if key != "id"})
    return result
