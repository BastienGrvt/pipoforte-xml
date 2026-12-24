"""PDMX (tar of .mxl + table) -> signatures, a table of the scores and one pack of their MusicXML.

python -m scorebank.extract raw/PDMX.csv raw/mxl.tar.gz work/bank

Kept: public domain or CC0 without a licence conflict, keyboard scores (or a voice and a
keyboard) printed on 2 or 3 staves, 8 measures and 50 notes at least, one of each signature.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
import tarfile
from collections import Counter
from multiprocessing import Pool

from lxml import etree

from . import signature

KEYBOARD = re.compile(r"^[0-7]$")  # MIDI programs: pianos, harpsichord, clavinet
MIN_MEASURES = 8
MIN_NOTES = 50


def clean(value: str) -> str | None:
    value = " ".join(value.split())
    return None if value in ("", "NA", "Title", "Composer") else value


# UTF-8 read as Latin-1, with bytes lost on the way: PDMX's table cannot be repaired, the score can be read
GARBLED = re.compile("[\u00c2\u00c3\u00d0\u00d1\u00d8\u00d9\u00e0-\u00ef][\u0080-\u00bf]")


def titles(xml: bytes) -> dict:
    root = etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))
    return {
        "title": clean(root.findtext("work/work-title") or root.findtext("movement-title") or ""),
        "composer": clean(root.findtext("identification/creator[@type='composer']") or ""),
    }


def repair(entry: dict, mxl: bytes) -> dict:
    if any(GARBLED.search(entry[key] or "") for key in ("title", "composer")):
        entry |= titles(signature.read_mxl(mxl))
    return entry


def wanted(row: dict) -> bool:
    if row["subset:no_license_conflict"] != "True" or row["subset:all_valid"] != "True":
        return False
    tracks = row["tracks"].split("-")
    if len(tracks) > 2 or not any(KEYBOARD.match(t) for t in tracks):
        return False
    return float(row["song_length.bars"] or 0) >= MIN_MEASURES and float(row["n_notes"] or 0) >= MIN_NOTES


def read_table(path: str) -> dict[str, dict]:
    csv.field_size_limit(10**9)
    rows = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if wanted(row):
                rows[os.path.basename(row["mxl"])] = {
                    "title": clean(row["title"]) or clean(row["song_name"]),
                    "subtitle": clean(row["subtitle"]),
                    "composer": clean(row["composer_name"]) or clean(row["artist_name"]),
                    "tracks": row["tracks"],
                    "rating": float(row["rating"] or 0),
                    "ratings": int(float(row["n_ratings"] or 0)),
                    "views": int(float(row["n_views"] or 0)),
                    "license": row["license"],
                }
    return rows


def work(item: tuple[str, bytes]):
    name, data = item
    try:
        score, staves = signature.measures(signature.read_mxl(data))
        if staves < 2:
            return name, None, "single staff"
        notes = sum(len(c) for m in score for c in m)
        if len(score) < MIN_MEASURES or notes < MIN_NOTES:
            return name, None, "too short"
        facts = {"staves": staves, "measures": len(score), "columns": sum(map(len, score)), "notes": notes}
        return name, (signature.encode(score), facts, data), None
    except signature.Unsupported as e:
        return name, None, str(e)
    except Exception as e:  # a broken file must not stop the build
        return name, None, "error " + type(e).__name__


def main(table: str, archive: str, out: str) -> None:
    rows = read_table(table)
    print(len(rows), "scores wanted", flush=True)

    def files():
        with tarfile.open(archive, "r|gz") as tar:
            for member in tar:
                name = os.path.basename(member.name)
                if member.isfile() and name in rows:
                    yield name, tar.extractfile(member).read()

    os.makedirs(out, exist_ok=True)
    skipped: Counter = Counter()
    seen: dict[bytes, dict] = {}
    entries = []
    with Pool() as pool, open(f"{out}/signatures.bin", "wb") as sig, open(f"{out}/scores.pack", "wb") as pack:
        # in the archive's order: the same copy of a score is kept at every build, its id is what an app remembers
        for name, result, why in pool.imap(work, files(), chunksize=64):
            if result is None:
                skipped[why] += 1
                continue
            data, facts, mxl = result
            digest = hashlib.sha1(data).digest()
            entry = repair({"id": name.removesuffix(".mxl"), **rows[name], **facts}, mxl)
            if digest in seen:
                skipped["same signature"] += 1
                # the copy people looked at most has the better title
                if entry["views"] > seen[digest]["views"]:
                    for key in ("title", "subtitle", "composer", "rating", "ratings", "views"):
                        seen[digest][key] = entry[key]
                continue
            entry |= {"sig": [sig.tell(), len(data)], "mxl": [pack.tell(), len(mxl)]}
            seen[digest] = entry
            entries.append(entry)
            sig.write(data)
            pack.write(mxl)
    with open(f"{out}/scores.jsonl", "w", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(len(entries), "scores kept;", dict(skipped.most_common()))


if __name__ == "__main__":
    main(*sys.argv[1:])
