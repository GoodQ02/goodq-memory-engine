"""Compare first sampled object labels on each published recording's source clock."""
from contextlib import closing
from pathlib import Path
import re

import catalog


def _intervals(db, recording=None):
    # A read-only library may predate interval reviews.
    if not any(row["name"] == "end_seconds" for row in db.execute("PRAGMA table_info(filming_month_reviews)")):
        return []
    clause = " AND p.id=?" if recording is not None else ""
    return [dict(row) for row in db.execute("""
        SELECT DISTINCT p.id AS recording, r.start_seconds AS start, r.end_seconds AS end
        FROM filming_month_reviews r JOIN published p ON p.id=r.recording
        WHERE r.start_seconds IS NOT NULL""" + clause + " ORDER BY p.id,start,end",
        (recording,) if recording is not None else ())]


def scopes(root):
    with closing(catalog.connect(root)) as db, db:
        db.execute("BEGIN")
        recordings = [{"id":r["id"], "name":Path(r["path"]).name}
                      for r in db.execute("SELECT id,path FROM published ORDER BY path,id")]
        return {"recordings":recordings, "intervals":_intervals(db)}


def compare(root, a, b, recording=None, start=None, end=None):
    labels = []
    for label in (a, b):
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 128:
            raise ValueError("Enter two object labels of up to 128 characters.")
        labels.append(" ".join(label.split()))
    keys = [label.casefold() for label in labels]
    if keys[0] == keys[1]:
        raise ValueError("Enter two different object labels.")
    # Spoken mentions use whole words, including multiword object names.
    patterns = [re.compile(r"(?<!\w)" + r"\s+".join(re.escape(word) for word in key.split()) + r"(?!\w)")
                for key in keys]
    interval = None
    with closing(catalog.connect(root)) as db, db:
        db.execute("BEGIN")
        where = " WHERE id=?" if recording is not None else ""
        args = (recording,) if recording is not None else ()
        results = {r["id"]:{"recording":r["id"], "name":Path(r["path"]).name, "a":None, "b":None,
                            "spoken_a":None, "spoken_b":None}
                   for r in db.execute("SELECT id,path FROM published" + where + " ORDER BY path,id", args)}
        if start is not None or end is not None:
            try:
                start, end = float(start), float(end)
            except (TypeError, ValueError):
                raise ValueError("Select a reviewed interval.") from None
            if recording is None or not any(r["start"] == start and r["end"] == end
                                            for r in _intervals(db, recording)):
                raise ValueError("This reviewed interval is unavailable.")
            interval = {"start":start, "end":end}
        filters = " AND e.recording=?" if recording is not None else ""
        if interval:
            # A transcript segment that extends outside the interval cannot
            # establish that the queried word was spoken within it.
            filters += " AND e.start>=? AND e.start<? AND e.end<=?"
            args += (start, end, end)
        for row in db.execute("""
            SELECT e.id,e.recording,e.kind,coalesce(c.text,e.original) AS text
            FROM evidence e JOIN published p ON e.recording=p.id LEFT JOIN corrections c ON c.id=e.id
            WHERE e.kind IN ('object','speech')""" + filters + " ORDER BY e.recording,e.start,e.id", args):
            result = results[row["recording"]]
            value = " ".join(row["text"].casefold().split())
            if row["kind"] == "object":
                for field, key in zip(("a","b"), keys):
                    if result[field] is None and value == key:
                        result[field] = row["id"]
            else:
                for field, pattern in zip(("spoken_a","spoken_b"), patterns):
                    if result[field] is None and pattern.search(value):
                        result[field] = row["id"]
        # Only decode detailed frame/word metadata for the selected source moments.
        for result in results.values():
            for field, spoken in (("a","spoken_a"), ("b","spoken_b")):
                if result[field] is not None:
                    result[spoken] = None
                for name in (field, spoken):
                    if result[name] is not None:
                        row = db.execute(catalog.SELECT + " WHERE e.id=?", (result[name],)).fetchone()
                        result[name] = catalog.unpack(row)
            first, second = result["a"], result["b"]
            if not first or not second:
                result["status"] = "missing"
            elif first["start"] == second["start"]:
                result["status"] = "tied"
            else:
                result["status"] = "a_first" if first["start"] < second["start"] else "b_first"
        return {"a":labels[0], "b":labels[1], "interval":interval, "results":list(results.values())}
