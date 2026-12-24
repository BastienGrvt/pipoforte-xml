import json
import random

from scorebank import signature
from scorebank.match import Bank


def melody(seed, measures=40):
    rng = random.Random(seed)
    return [
        [sorted({(0, rng.randint(0, 12)), (rng.randint(0, 1), rng.randint(-2, 10))}) for _ in range(6)]
        for _ in range(measures)
    ]


def bank(path, scores):
    at = 0
    with open(path / "signatures.bin", "wb") as sig, open(path / "scores.jsonl", "w") as table:
        for i, score in enumerate(scores):
            data = signature.encode(score)
            sig.write(data)
            table.write(json.dumps({"id": str(i), "sig": [at, len(data)]}) + "\n")
            at += len(data)
    return Bank(str(path))


def test_finds_the_place_despite_misread_notes(tmp_path):
    scores = [melody(i) for i in range(20)]
    found = bank(tmp_path, scores)
    page = [list(c) for m in scores[7][10:30] for c in m]
    rng = random.Random(1)
    for column in rng.sample(page, 18):
        column[0] = (0, column[0][1] + 1)
    del page[50], page[80]
    best = found.find(page)[0]
    assert best["score"] == 7
    assert best["confidence"] > 0.8
    assert abs(best["measures"][0] - 11) <= 1 and abs(best["measures"][1] - 30) <= 1


def test_an_unknown_page_gets_a_low_confidence(tmp_path):
    found = bank(tmp_path, [melody(i) for i in range(20)])
    results = found.find([c for m in melody(99)[:20] for c in m])
    assert all(r["confidence"] < 0.5 for r in results)
