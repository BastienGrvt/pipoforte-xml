"""Finds the scores of the bank a page comes from.

1. Short runs of columns (grams) shared by the page and the bank vote for a score and a place in it.
2. The best places are aligned note by note with the page; the share of notes in common is the confidence.

python -m scorebank.match work/bank pages.jsonl results.jsonl
"""

from __future__ import annotations

import json
import sys
import time

import numpy as np
from numba import njit

from .signature import FIRST, LOWEST, MAX_STAVES, POSITIONS

JOINT = 3  # columns in a gram of all staves
SINGLE = 5  # columns in a gram of one staff alone, whichever it is
COMMON = 4000  # grams found more often than this say nothing
BIN = 32  # columns; a vote also counts for the next bin
CANDIDATES = 24
MARGIN = 48

_rng = np.random.default_rng(20261224)
NOTE = _rng.integers(1, 2**63, 128, dtype=np.uint64) * np.uint64(2) + np.uint64(1)
STEP = np.uint64(0x9E3779B97F4A7C15)


@njit(cache=True)
def _count(data):
    columns = 0
    for b in data:
        columns += (b & 0x80) != 0
    return columns


@njit(cache=True)
def _columns(data, starts, note, columns):
    """For each column: its hash, the hash of each staff, its notes as 2 x 64 bits, score and measure."""
    whole = np.zeros(columns, np.uint64)
    staff = np.zeros((columns, 3), np.uint64)
    bits = np.zeros((columns, 2), np.uint64)
    score = np.zeros(columns, np.int32)
    measure = np.zeros(columns, np.int32)
    c, s, m = -1, -1, 0
    for i in range(len(data)):
        while s + 1 < len(starts) and starts[s + 1] <= i:
            s += 1
            m = 0
        b = data[i]
        if b == 126:
            m += 1
            continue
        if b & 0x80:
            c += 1
            score[c] = s
            measure[c] = m
        v = b & 0x7F
        whole[c] += note[v]
        staff[c, v // 42] += note[v % 42]
        bits[c, v // 64] |= np.uint64(1) << np.uint64(v % 64)
    return whole, staff, bits, score, measure


@njit(cache=True)
def _grams(whole, staff, score, step, joint, single):
    n = len(whole)
    keys = np.zeros(n * 4, np.uint64)
    where = np.zeros(n * 4, np.int32)
    k = 0
    for i in range(n - joint + 1):
        if score[i] != score[i + joint - 1]:
            continue
        h = np.uint64(joint)
        for j in range(joint):
            h = h * step + whole[i + j]
        keys[k] = h ^ (h >> np.uint64(29))
        where[k] = i
        k += 1
    recent = np.zeros((single,), np.int64)
    for s in range(3):
        filled = 0
        for i in range(n):
            if i and score[i] != score[i - 1]:
                filled = 0
            if staff[i, s] == 0:
                continue
            for j in range(single - 1):
                recent[j] = recent[j + 1]
            recent[single - 1] = i
            filled += 1
            if filled < single:
                continue
            h = np.uint64(single)
            same = True
            for j in range(single):
                h = h * step + staff[recent[j], s]
                same = same and staff[recent[j], s] == staff[recent[0], s]
            if same:  # a repeated note or chord
                continue
            keys[k] = h ^ (h >> np.uint64(29))
            where[k] = recent[0]
            k += 1
    return keys[:k], where[:k]


@njit(cache=True)
def _popcount(x):
    n = 0
    while x:
        x &= x - np.uint64(1)
        n += 1
    return n


@njit(cache=True)
def _align(a, b):
    """Local alignment of two runs of columns. Returns the notes in common and both ends in each."""
    n, m = len(a), len(b)
    size_a = np.array([_popcount(x[0]) + _popcount(x[1]) for x in a])
    size_b = np.array([_popcount(x[0]) + _popcount(x[1]) for x in b])
    best = np.zeros((n + 1, m + 1), np.float32)
    path = np.zeros((n + 1, m + 1), np.int8)
    common = np.zeros((n + 1, m + 1), np.int16)
    top, ti, tj = 0.0, 0, 0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            shared = _popcount(a[i - 1, 0] & b[j - 1, 0]) + _popcount(a[i - 1, 1] & b[j - 1, 1])
            common[i, j] = shared
            likeness = 2.0 * shared / (size_a[i - 1] + size_b[j - 1])
            value, how = best[i - 1, j - 1] + likeness - 0.4, 1
            up, left = best[i - 1, j] - 0.3, best[i, j - 1] - 0.3
            if up > value:
                value, how = up, 2
            if left > value:
                value, how = left, 3
            if value <= 0:
                value, how = 0.0, 0
            best[i, j], path[i, j] = value, how
            if value > top:
                top, ti, tj = value, i, j
    i, j, notes = ti, tj, 0
    while path[i, j]:
        if path[i, j] == 1:
            notes += common[i, j]
            i -= 1
            j -= 1
        elif path[i, j] == 2:
            i -= 1
        else:
            j -= 1
    return notes, i, ti, j, tj


class Columns:
    def __init__(self, data: np.ndarray, starts: np.ndarray) -> None:
        self.whole, self.staff, self.bits, self.score, self.measure = _columns(data, starts, NOTE, _count(data))
        self.keys, self.where = _grams(self.whole, self.staff, self.score, STEP, JOINT, SINGLE)


class Bank:
    def __init__(self, path: str) -> None:
        self.scores = [json.loads(line) for line in open(f"{path}/scores.jsonl", encoding="utf-8")]
        data = np.fromfile(f"{path}/signatures.bin", np.uint8)
        starts = np.array([s["sig"][0] for s in self.scores], np.int64)
        self.columns = Columns(data, starts)
        order = np.argsort(self.columns.keys)
        self.keys, self.where = self.columns.keys[order], self.columns.where[order]
        self.first = np.searchsorted(self.columns.score, np.arange(len(starts)))
        self.last = np.searchsorted(self.columns.score, np.arange(len(starts)), "right")

    def find(self, page: list[list[tuple[int, int]]], keep: int = 5) -> list[dict]:
        page = [[(s, p) for s, p in column if s < MAX_STAVES] for column in page]
        data = bytes(
            (0 if i else FIRST) | (s * POSITIONS + min(max(p, LOWEST), LOWEST + POSITIONS - 1) - LOWEST)
            for column in page
            for i, (s, p) in enumerate(column)
        )
        if len(page) < SINGLE:
            return []
        query = Columns(np.frombuffer(data, np.uint8), np.zeros(1, np.int64))
        lo, hi = np.searchsorted(self.keys, query.keys), np.searchsorted(self.keys, query.keys, "right")
        found = hi - lo
        spots, weights = [], []
        for a, b, n, w in zip(lo, hi, found, query.where):
            if 0 < n <= COMMON:
                at = self.where[a:b]
                spots.append(np.stack([self.columns.score[at], at - self.first[self.columns.score[at]] - w]))
                weights.append(np.full(n, np.log(len(self.keys) / n), np.float32))
        if not spots:
            return []
        score, diagonal = np.concatenate(spots, 1).astype(np.int64)
        weight = np.concatenate(weights)
        offset = 1 << 20
        bins = (diagonal + offset) // BIN
        key = np.concatenate([score << 24 | bins, score << 24 | (bins + 1)])
        unique, inverse = np.unique(key, return_inverse=True)
        votes = np.bincount(inverse, np.concatenate([weight, weight]))
        results: dict[int, dict] = {}
        for c in np.argsort(-votes)[:CANDIDATES]:
            s, start = int(unique[c] >> 24), (int(unique[c] & 0xFFFFFF) - 1) * BIN - offset
            a = max(self.first[s], self.first[s] + start - MARGIN)
            b = min(self.last[s], self.first[s] + start + 2 * BIN + len(page) + MARGIN)
            if b <= a:
                continue
            notes, qa, qb, ba, bb = _align(query.bits, self.columns.bits[a:b])
            if qb <= qa:
                continue
            all_notes = sum(map(len, page))
            here = sum(bin(int(x)).count("1") for x in self.columns.bits[a + ba : a + bb].ravel())
            result = {
                "score": s,
                "confidence": round(2 * notes / (all_notes + here), 3),
                "votes": round(float(votes[c]), 1),
                "measures": [int(self.columns.measure[a + ba]), int(self.columns.measure[a + bb - 1])],
            }
            if s not in results or results[s]["confidence"] < result["confidence"]:
                results[s] = result
        return sorted(results.values(), key=lambda r: -r["confidence"])[:keep]


def main(bank_path: str, pages: str, out: str) -> None:
    start = time.perf_counter()
    bank = Bank(bank_path)
    print(f"{len(bank.scores)} scores, {len(bank.columns.whole)} columns, {len(bank.keys)} grams, {time.perf_counter() - start:.1f} s")
    spent = []
    with open(out, "w", encoding="utf-8") as f:
        for line in open(pages):
            page = json.loads(line)
            columns = [[tuple(n) for n in c] for s in page.get("systems", []) for c in s["columns"]]
            start = time.perf_counter()
            found = bank.find(columns)
            spent.append(time.perf_counter() - start)
            for r in found:
                r |= {k: bank.scores[r["score"]][k] for k in ("id", "title", "composer", "measures")} | {"at": r["measures"]}
            f.write(json.dumps({"page": page["page"], "notes": sum(map(len, columns)), "error": page.get("error"), "found": found}, ensure_ascii=False) + "\n")
    print(f"{len(spent)} pages, {1000 * np.median(spent):.0f} ms each (median)")


if __name__ == "__main__":
    main(*sys.argv[1:])
