"""Pages -> columns of noteheads, with homr's detection only (no transformer), as the app would do.

python eval/photo.py out.jsonl page.png ...     (homr's checkout in PYTHONPATH)
"""

from __future__ import annotations

import json
import multiprocessing
import os
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

NEAR = 0.7  # noteheads closer than this many staff spaces are one column
SAME_STEM = 1.6


def columns_of(notes: list[tuple[float, int, int, object]], unit: float) -> list[list[tuple[int, int]]]:
    """notes: (x, staff, position, stem id or None), one system. Seconds print a note beside its
    chord: the shared stem keeps it in its column."""
    columns: list[dict] = []
    for x, staff, position, stem in sorted(notes, key=lambda n: n[0]):
        last = columns[-1] if columns else None
        near = last is not None and x - last["x"] < NEAR * unit
        stemmed = last is not None and stem is not None and stem in last["stems"] and x - last["x"] < SAME_STEM * unit
        if not (near or stemmed):
            last = {"x": x, "notes": set(), "stems": set()}
            columns.append(last)
        last["notes"].add((staff, position))
        if stem is not None:
            last["stems"].add(stem)
    return [sorted(c["notes"]) for c in columns]


def place(staffs: list, note) -> tuple[int, int]:
    """The staff nearest to the note where it stands (the page may be tilted), and its position there.

    homr counts a grand staff's ten lines as one staff: the position is counted again."""
    x, y = note.center
    best = None
    for i, staff in enumerate(staffs):
        point = min(staff.grid, key=lambda p: abs(p.x - x))
        distance = max(point.y[0] - y, y - point.y[-1], 0)
        if best is None or distance < best[0]:
            best = (distance, i, point)
    return best[1], int(best[2].find_position_in_unit_sizes(note.box))


def read(path: str) -> dict:
    from homr.main import detect_single_staffs, group_staffs
    from homr.model import BarLine, Note

    start = time.perf_counter()
    config = SimpleNamespace(enable_debug=False, enable_cache=False, segnet_use_gpu=False)
    single = detect_single_staffs(path, config)
    detected = time.perf_counter()
    systems = group_staffs(single.predictions, single.staffs)
    systems.sort(key=lambda s: s.staffs[0].min_y)
    out = []
    for system in systems:
        staffs = [half for staff in system.staffs for half in (staff.split() if staff.is_grandstaff else (staff,))]
        notes, bars = [], 0
        for staff in staffs:
            for symbol in staff.symbols:
                if isinstance(symbol, Note):
                    i, position = place(staffs, symbol)
                    notes.append((float(symbol.center[0]), i, position, id(symbol.stem) if symbol.stem else None))
                elif isinstance(symbol, BarLine) and staff is staffs[0]:
                    bars += 1
        unit = float(sum(s.average_unit_size for s in staffs) / len(staffs))
        out.append({"staves": len(staffs), "bars": bars, "columns": columns_of(notes, unit)})
    return {"systems": out, "detect_s": round(detected - start, 2), "group_s": round(time.perf_counter() - detected, 2)}


def pin(cores) -> None:
    """One core and one thread per worker: several onnxruntime pools on the same cores crawl."""
    os.sched_setaffinity(0, {cores.get()})
    import onnxruntime

    session = onnxruntime.InferenceSession

    def single(*args, **kwargs):
        options = kwargs.pop("sess_options", None) or onnxruntime.SessionOptions()
        options.intra_op_num_threads = 1
        return session(*args, sess_options=options, **kwargs)

    onnxruntime.InferenceSession = single


def one(path: str) -> dict:
    try:
        return {"page": path, **read(path)}
    except Exception as e:
        return {"page": path, "error": f"{type(e).__name__}: {e}"}


def main(out: str, pages: list[str]) -> None:
    done = set()
    if os.path.exists(out):
        with open(out) as f:
            done = {json.loads(line)["page"] for line in f}
    pages = sorted((p for p in pages if p not in done), key=lambda p: zlib.crc32(p.encode()))  # any part is a fair sample
    jobs = int(os.environ.get("JOBS", "3"))
    cores = multiprocessing.Queue()
    for core in range(jobs):
        cores.put(core)
    with ProcessPoolExecutor(jobs, initializer=pin, initargs=(cores,)) as pool, open(out, "a") as f:
        for result in pool.map(one, pages):
            f.write(json.dumps(result) + "\n")
            f.flush()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
