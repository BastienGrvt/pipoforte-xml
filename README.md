# pipoforte-xml

Free piano scores (MusicXML) and a *signature* of each, so that [Pipoforte](https://github.com/BastienGrvt/pipoforte) can recognise a photographed page before transcribing it.

## How it works

The signature of a score is where its noteheads sit on the staves, moment after moment. No rhythm, accidental, key or clef: only what the first, quick step of the recognition already sees on a photo. One byte per notehead (`scorebank/signature.py`).

1. The app reads the noteheads of the page.
2. Short runs of notes shared with the bank vote for a score and a place in it.
3. The best places are compared note by note. The share of notes in common is the confidence.

The search runs on the device. Nothing about the photo leaves it: only the matched score is downloaded.

## Published files

Each release holds:

| File | Use |
|---|---|
| `bank.json` | format, version, number of scores, size and SHA-256 of the two others |
| `signatures.gz` | identifiers, titles, composers, catalogue numbers and signatures; Pipoforte carries a copy and can fetch a newer one |
| `scores.pack` | the compressed MusicXML files end to end; one is read with an HTTP range request |

The layout of `signatures.gz` is described in `scorebank/pack.py`.

The offsets in `signatures.gz` are those of the `scores.pack` of the same release: a client reads the pack at `releases/download/v<version>/scores.pack`, never at `latest`. Releases therefore stay online. `releases/latest/download/bank.json` tells whether a newer bank exists; a client ignores a `format` it does not know.

## Building

```sh
nix develop
U=https://zenodo.org/api/records/15571083/files
mkdir -p raw && curl -L -o raw/PDMX.csv $U/PDMX.csv/content && curl -L -o raw/mxl.tar.gz $U/mxl.tar.gz/content
python -m scorebank.extract raw/PDMX.csv raw/mxl.tar.gz work/bank    # about 6 minutes on 6 cores
python -m scorebank.pack work/bank work/release 1    # 1: the version, published as release v1
python -m pytest -q
```

`eval/` turns PDF pages into test images and reads them with [homr](https://github.com/liebharc/homr)'s detection, the one Pipoforte carries.

## Titles, composers, catalogue numbers

PDMX's titles are typed by hand. `scorebank/metadata.py` gives each published score one composer name per person (`people.txt`), a catalogue number when it is certain, and a title without the rest; `overrides.jsonl` holds what rules cannot decide. It also leaves out homages, modern reworkings and protected arrangements.

The identifier of a score is PDMX's. It stays the same from one release to the next.

## Where the scores come from

[PDMX](https://zenodo.org/records/15571083) (Long, Novack, Berg-Kirkpatrick, McAuley, 2024), CC BY 4.0: MuseScore files their authors marked public domain or CC0. Kept here: keyboard scores on 2 or 3 staves, 8 measures and 50 notes at least, without a licence conflict, identical signatures once.

That mark is each uploader's own, and recent songs carry it too. Only works of composers who died before 1931 are therefore published (`scorebank/composers.txt`). If a score should not be here, open an issue and it will be removed.
