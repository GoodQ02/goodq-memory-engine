"""Cross-recording object candidates and directional, owner-reviewed decisions."""
from collections import defaultdict
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess

from catalog import SELECT, connect, sighting_reviews, unpack
from staging import job_dir


def references(root):
    with closing(connect(root)) as db, db:
        db.execute("BEGIN")
        return [unpack(db.execute(SELECT + " WHERE e.id=?", (key,)).fetchone())
                for key in sorted({r["reference"] for r in sighting_reviews(db)})]


def object_row(db, key):
    row = db.execute(SELECT + " WHERE e.kind='object' AND e.id=?", (key,)).fetchone()
    if row is None:
        raise ValueError("select a published object observation")
    return unpack(row)


def reviewed_texts(db, reference):
    columns = {row["name"] for row in db.execute("PRAGMA table_info(sighting_reviews)")}
    if "reference_text" not in columns:
        return {}
    return {row["candidate"]: (row["reference_text"], row["candidate_text"])
            for row in db.execute("""SELECT candidate,reference_text,candidate_text FROM sighting_reviews
                WHERE reference=? AND reference_text IS NOT NULL""", (reference,))}


def review(root, reference, candidate, decision, *, expected_texts=None):
    if decision not in ("confirmed", "rejected", "candidate"):
        raise ValueError("decision must be confirmed, rejected or candidate")
    with closing(connect(root, True)) as db, db:
        a, b = object_row(db, reference), object_row(db, candidate)
        texts = [a["text"], b["text"]]
        if expected_texts is not None and expected_texts != texts:
            raise ValueError("the selected object labels have changed")
        if a["recording"] == b["recording"] or a["original"] != b["original"]:
            raise ValueError("choose a detection of the same class in another recording")
        if decision == "candidate":
            db.execute("DELETE FROM sighting_reviews WHERE reference=? AND candidate=?", (reference, candidate))
        else:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(sighting_reviews)")}
            if "reference_text" not in columns:
                db.execute("ALTER TABLE sighting_reviews ADD COLUMN reference_text TEXT")
                db.execute("ALTER TABLE sighting_reviews ADD COLUMN candidate_text TEXT")
            db.execute("""INSERT INTO sighting_reviews(reference,candidate,decision,reference_text,candidate_text)
                          VALUES(?,?,?,?,?) ON CONFLICT(reference,candidate) DO UPDATE SET decision=excluded.decision,
                          reference_text=excluded.reference_text,candidate_text=excluded.candidate_text""",
                       (reference, candidate, decision, *texts))
    return {"reference": reference, "candidate": candidate, "decision": decision}


def descriptors(root, objects):
    saved = {}
    missing = defaultdict(lambda: defaultdict(list))
    for row in objects:
        detail = row["detail"]
        if "appearance_v1" in detail:
            saved[row["id"]] = detail["appearance_v1"]
        else:
            path = str(job_dir(root, row["recording"]) / "ocr.sqlite")
            missing[path][detail["frame_id"]].append((row["id"], detail["bbox"]))
    if missing:
        # Older libraries already retain the exact source pixels. No re-ingestion is needed.
        worker = Path(__file__).with_name("object_appearance.py")
        result = subprocess.run([os.environ["GOODQ_OCR_PYTHON"], "-I", str(worker)],
                                input=json.dumps(missing), stdout=subprocess.PIPE, text=True, check=True)
        saved.update(json.loads(result.stdout))
    return saved


def similarity(a, b):
    # Histogram overlap plus spatial color agreement, both on a 0–1 scale.
    overlap = sum(min(x, y) for x, y in zip(a["hist"], b["hist"])) / 1024
    distance = sum(abs(x - y) for x, y in zip(a["layout"], b["layout"])) / (48 * 255)
    return 0.60 * overlap + 0.40 * (1 - distance)


def candidates(root, reference):
    with closing(connect(root)) as db, db:
        db.execute("BEGIN")
        anchor = object_row(db, reference)
        rows = [unpack(r) for r in db.execute(SELECT + """
            WHERE e.kind='object' AND e.original=? AND e.recording<>?
            """, (anchor["original"], anchor["recording"]))]
        decisions = {r["candidate"]: r["decision"] for r in sighting_reviews(db, " WHERE s.reference=?", (reference,))}
        if not rows:
            return []
        features = descriptors(root, [anchor, *rows])
        if not features[reference]:
            raise ValueError("reference has no usable object crop")
        result = []
        for row in rows:
            feature = features[row["id"]]
            if feature:
                row["similarity"] = similarity(features[reference], feature)
                row["decision"] = decisions.get(row["id"], "candidate")
                result.append(row)
        return sorted(result, key=lambda r: (-r["similarity"], r["recording"], r["start"], r["id"]))
