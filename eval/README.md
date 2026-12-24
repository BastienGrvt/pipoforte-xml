# Does a page find its score?

2026-12-24, 185 pages drawn at random from a set of 371, read with homr's detection and searched in the whole bank (26,975 scores, before `publish_filter`) and in the published one (1,835 scores).

| Pages | Source | In the bank | Found | Wrongly found |
|---|---|---|---|---|
| 91 | Mutopia engravings of Bach, Beethoven, Chopin, made to look like phone photos (`render.py --photo`) | 75 | 74 | 0 |
| 16 | *The Well-Tempered Clavier*, 1893 edition, same treatment | 15 | 15 | 0 |
| 36 | Beethoven sonatas (1876) and Chopin (Kullak, 1880) scanned by the Library of Congress | 22 | 22 | 0 |
| 42 | Songs and salon pieces of [sheet-music-photos](https://github.com/liebharc/sheet-music-photos): 15 real phone photos, 27 scans treated as above | 0 | 0 | 0 |

Run again on release v1 (1,763 scores, after `metadata.py`): the same 111 pages, none wrongly.

"Found" is a confidence of 0.5 or more. The lowest right answer above it is 0.63, the highest wrong one below it 0.33 (0.24 in the published bank): the threshold sits in an empty gap. The one miss is Chopin's prelude op. 28 no. 14 (0.37), whose only copy is in a file of all 24 preludes.

Whether a page is in the bank was decided by its titles, and by eye for the doubtful pages. The search takes about 30 ms per page on a desktop core.

Not measured yet: real phone photos of pieces that are in the bank, and the time on a tablet.

```sh
python eval/render.py score.pdf img/score --photo 1 2
PYTHONPATH=<homr checkout>:<stub of homr's title detection> JOBS=6 python eval/photo.py pages.jsonl img/*.jpg
python -m scorebank.match work/bank pages.jsonl results.jsonl
```
