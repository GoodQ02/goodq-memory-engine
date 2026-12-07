"""Measure packaged queries on a disposable synthetic catalog, without decoding media."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import catalog


def populate(root, first, stop):
    with closing(catalog.connect(root, True)) as db, db:
        for i in range(first, stop):
            rec = f"tape-{i:04d}"
            db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)", (rec, rec, rec+".mp4", 100, "{}"))
            objects = ["cup"]*50 + ["cat"]*50
            if i % 2:
                objects.reverse()
            rows = [(f"{rec}-{j}", rec, "object", j, j, label, "{}") for j,label in enumerate(objects)]
            if i == 0:
                rows.append(("early-line", rec, "speech", 90, 92, "I left the cobalt compass at home.", "{}"))
            db.executemany("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)", rows)
            db.executemany("INSERT INTO words VALUES(?,?)", ((row[0],row[5]) for row in rows))


def measure(exe, library, count):
    def timed(*args):
        start = perf_counter()
        data = json.loads(subprocess.check_output([exe, args[0], library, *args[1:]]))
        return data, round(perf_counter()-start, 3)
    sequence, elapsed = timed("sequence","cup","cat")
    rows = sequence["results"]
    assert len(rows) == count
    for i, row in enumerate(rows):
        assert row["status"] == ("b_first" if i % 2 else "a_first")
        assert {row[k]["start"] for k in ("a","b")} == {0, 50}
    answer, search = timed("ask","What did they say about the cobalt compass?")
    assert answer["status"] == "supported" and answer["citations"][0]["id"] == "early-line"
    return {"recordings":count, "synthetic_rows":100*count+1,
            "catalog_bytes":(library/"catalog.sqlite").stat().st_size,
            "sequence_seconds":elapsed, "speech_seconds":search, "correct_pairs":count,
            "old_target_rank":1}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        populate(root, 0, 10)
        small = measure(sys.argv[1], root, 10)
        populate(root, 10, 1000)
        print(json.dumps([small, measure(sys.argv[1], root, 1000)], indent=2))
