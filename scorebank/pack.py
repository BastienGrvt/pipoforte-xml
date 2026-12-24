"""The built bank -> the files the app reads.

python -m scorebank.pack work/bank work/release 1        (1: the version, published as release v1)

Only the scores publish_filter allows are published. Files:

bank.json        what is published: format, version, counts, name, size and SHA-256 of the two others
signatures.gz    downloaded once: "PFSB", format, number of scores, size of the table (little-endian
                 32 bits each), the table (one JSON array per line, FIELDS), then all the signatures
scores.pack      the compressed MusicXML files end to end, one read by HTTP range after a match
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import struct
import sys
from datetime import date

from lxml import etree

from . import metadata, signature
from .publish_filter import allowed

FIELDS = ("id", "title", "composer", "opus", "staves", "measures", "signature bytes", "pack offset", "pack bytes", "views")


def heading(xml: bytes) -> dict:
    """What the score says of itself: its title fields and the text printed at the head of the page."""
    root = etree.fromstring(xml, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True))

    def text(path: str) -> str:
        return " ".join((root.findtext(path) or "").split())

    page = dict.fromkeys(" ".join((words.text or "").split()) for words in root.iterfind("credit/credit-words"))
    return {
        "work": text("work/work-title") or text("movement-title"),
        "number": text("work/work-number"),
        "creator": text("identification/creator[@type='composer']"),
        "page": " / ".join(filter(None, page))[:180],
    }


def described_score(score: dict, mxl: bytes) -> dict:
    entry = {k: v for k, v in (score | heading(signature.read_mxl(mxl))).items() if v not in (None, "", "Title", "Composer")}
    return metadata.clean(entry)


def described(path: str) -> dict:
    with open(path, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return {"name": os.path.basename(path), "bytes": os.path.getsize(path), "sha256": digest}


def main(bank: str, out: str, version: str) -> None:
    os.makedirs(out, exist_ok=True)
    scores = [json.loads(line) for line in open(f"{bank}/scores.jsonl", encoding="utf-8")]
    scores = [s for s in scores if allowed(s)]
    lines, signatures, excluded = [], [], 0
    with (
        open(f"{bank}/signatures.bin", "rb") as sig,
        open(f"{bank}/scores.pack", "rb") as old,
        open(f"{out}/scores.pack", "wb") as pack,
    ):
        for s in scores:
            old.seek(s["mxl"][0])
            mxl = old.read(s["mxl"][1])
            known = described_score(s, mxl)
            if known["exclude"]:
                excluded += 1
                continue
            sig.seek(s["sig"][0])
            signatures.append(sig.read(s["sig"][1]))
            row = [s["id"], known["title"], known["composer"], known["opus"], s["staves"], s["measures"], s["sig"][1], pack.tell(), len(mxl), s["views"]]
            pack.write(mxl)
            lines.append(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
    table = "\n".join(lines).encode()
    with open(f"{out}/signatures.gz", "wb") as raw, gzip.GzipFile("", "wb", 9, raw, mtime=0) as z:
        z.write(b"PFSB" + struct.pack("<III", signature.FORMAT, len(lines), len(table)) + table + b"".join(signatures))
    manifest = {
        "format": signature.FORMAT,
        "version": int(version),
        "date": date.today().isoformat(),
        "scores": len(lines),
        "fields": FIELDS,
        "source": "PDMX, https://zenodo.org/records/15571083, CC BY 4.0",
        "files": [described(f"{out}/signatures.gz"), described(f"{out}/scores.pack")],
    }
    with open(f"{out}/bank.json", "w") as f:
        json.dump(manifest, f, indent=2)
    print(json.dumps(manifest, indent=2), excluded, "scores excluded by their metadata")


if __name__ == "__main__":
    main(*sys.argv[1:])
