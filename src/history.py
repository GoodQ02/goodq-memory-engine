"""Compare directly reviewed object sightings against a sourced, owner-reviewed event."""
import calendar
from contextlib import closing
from datetime import date
import hashlib
import json

import catalog
import filming_dates
import sightings


def _moment(row):
    item = catalog.unpack(row)
    # Only the reader's playback fields are needed. Voice/face embeddings can be large.
    item["detail"] = {k: v for k, v in item["detail"].items()
                      if k in ("frame_id", "bbox", "page", "citations", "basis")}
    return item


def _read(db, key, kind=None):
    row = db.execute(catalog.SELECT + " WHERE e.id=?", (key,)).fetchone()
    if row is None or (kind is not None and row["kind"] != kind):
        raise ValueError("unknown published observation")
    return _moment(row)


def options(root):
    with closing(catalog.connect(root)) as db, db:
        db.execute("BEGIN")
        refs = sorted({r["reference"] for r in catalog.sighting_reviews(db)})
        events = db.execute(catalog.SELECT + " WHERE e.kind='event' ORDER BY e.recording,e.start,e.id")
        return {"references": [_read(db, key, "object") for key in refs],
                "events": [_moment(row) for row in events]}


def _event(db, key):
    event = _read(db, key, "event")
    sources = []
    for source_id in event["detail"]["citations"]:
        row = _read(db, source_id)
        row["dates"] = (filming_dates.explicit_dates(row["text"])
                        if row["kind"] in ("speech", "ocr", "page") else [])
        if row["kind"] in ("voice", "face"):
            person = db.execute("""SELECT p.id,p.name FROM people p JOIN assignments a
                                  ON a.person=p.id WHERE a.id=?""", (source_id,)).fetchone()
            row["person"] = dict(person) if person else None
        sources.append(row)
    return event, sources


def _saved(db, event_id):
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='history_event_reviews'").fetchone():
        row = db.execute("SELECT revision,decision FROM history_event_reviews WHERE event=?",
                         (event_id,)).fetchone()
        if row:
            return row["revision"], json.loads(row["decision"])
    return 0, {}


def _basis(event, sources):
    # The review editor can remain open while another reader corrects its citations.
    content = [event["text"], [(r["id"], r["text"], r.get("person")) for r in sources]]
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def _state(db, key):
    event, sources = _event(db, key)
    revision, decision = _saved(db, key)
    state = {"event": event, "sources": sources, "revision": revision, "decision": decision,
             "interval_status": "missing_interval", "basis": _basis(event, sources)}
    if decision.get("start_date"):
        texts = {r["id"]: r["text"] for r in sources}
        revised = (event["text"] != decision["event_text"] or
                   any(texts.get(k) != v for k, v in decision["date_texts"].items()))
        conflicting = [{"source": r["id"], "date": d} for r in sources for d in r["dates"]
                       if not decision["start_date"] <= d <= decision["end_date"]]
        state["date_conflicts"] = conflicting
        state["interval_status"] = ("source_changed" if revised else
                                    "conflicting_event_dates" if conflicting else "reviewed")
    if decision.get("place_source"):
        state["place_source_changed"] = any(r["id"] == decision["place_source"]
                                            and r["text"] != decision["place_text"] for r in sources)
    return state


def read_event(root, event):
    with closing(catalog.connect(root)) as db, db:
        db.execute("BEGIN")
        return _state(db, event)


def export_reviews(db, recording):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='history_event_reviews'").fetchone():
        return []
    keys = db.execute("""SELECT r.event FROM history_event_reviews r
        JOIN evidence e ON e.id=r.event JOIN published p ON p.id=e.recording
        WHERE e.recording=? AND r.decision<>'{}' ORDER BY e.start,e.id""", (recording,))
    return [_state(db, row["event"]) for row in keys]


def review(root, event, start_source=None, start_date=None, end_source=None, end_date=None,
           recollection="", place="", place_source=None, clear=False, revision=0, basis=None):
    with closing(catalog.connect(root, True)) as db, db:
        current, sources = _event(db, event)
        if basis is not None and basis != _basis(current, sources):
            raise ValueError("the cited evidence has changed")
        by_id = {r["id"]: r for r in sources}
        previous, _ = _saved(db, event)
        if type(revision) is not int or previous != revision:
            raise ValueError("the event review has changed")
        if type(clear) is not bool or not isinstance(place, str) or not isinstance(recollection, str):
            raise ValueError("invalid event review")
        if len(place) > 240 or len(recollection) > 4000:
            raise ValueError("event note is too long")
        decision = {}
        if not clear:
            if any((start_source, start_date, end_source, end_date)):
                for key, value in ((start_source, start_date), (end_source, end_date)):
                    if key not in by_id or value not in by_id[key]["dates"]:
                        raise ValueError("select a date from a cited speech, screen text or page")
                if start_date > end_date:
                    raise ValueError("event ends before it starts")
                decision.update(start_source=start_source, start_date=start_date, end_source=end_source,
                                end_date=end_date, event_text=current["text"],
                                date_texts={key: by_id[key]["text"] for key in (start_source, end_source)})
            if place.strip() or place_source:
                if not place.strip() or place_source not in by_id:
                    raise ValueError("the reviewed place needs a name and a source moment")
                decision.update(place=place.strip(), place_source=place_source,
                                place_text=by_id[place_source]["text"])
            if recollection.strip():
                decision["recollection"] = recollection.strip()
            if not decision:
                raise ValueError("choose an event interval or record a place or recollection")
        db.execute("""CREATE TABLE IF NOT EXISTS history_event_reviews(
            event TEXT PRIMARY KEY REFERENCES evidence(id) ON DELETE CASCADE,
            revision INTEGER NOT NULL, decision TEXT NOT NULL)""")
        # A cleared decision retains its revision so a stale tab cannot restore it.
        db.execute("""INSERT INTO history_event_reviews VALUES(?,?,?) ON CONFLICT(event)
                   DO UPDATE SET revision=excluded.revision,decision=excluded.decision""",
                   (event, previous + 1, json.dumps(decision)))
        return _state(db, event)


def film_month(db, row, decisions):
    support = []
    months = set()
    stale = False
    for d in decisions:
        bounds = d.get("interval")
        if bounds and not (bounds["start"] <= row["start"] < bounds["end"] and row["end"] <= bounds["end"]):
            continue
        parts = d["parts"]
        month = date(parts["year"], parts["month"], 1)
        months.add(month)
        evidence = []
        for role in ("spoken", "on_screen"):
            source = _read(db, d[role]["id"])
            source["date"] = d[role]["date"]
            evidence.append(source)
            source["review_text"] = d[role]["review_text"]
            stale |= source["text"] != source["review_text"]
        support.append({"month": month.isoformat()[:7], "interval": bounds, "sources": evidence})
    if not months:
        return support, "missing_filming_date", None
    if stale or len(months) != 1:
        return support, "filming_source_changed" if stale else "conflicting_filming_dates", None
    month, = months
    last = month.replace(day=calendar.monthrange(month.year, month.month)[1])
    return support, "reviewed", (month.isoformat(), last.isoformat())


def compare(root, reference, event):
    with closing(catalog.connect(root)) as db, db:
        db.execute("BEGIN")
        anchor = _read(db, reference, "object")
        state = _state(db, event)
        # Reviews are directional; only explicit links from this reference qualify.
        reviews = list(catalog.sighting_reviews(db, " WHERE s.reference=?", (reference,)))
        opposed = {r["reference"] for r in catalog.sighting_reviews(db, " WHERE s.candidate=?", (reference,))
                   if r["decision"] == "rejected"}
        reviewed_texts = sightings.reviewed_texts(db, reference)
        rows = []
        for r in reviews:
            if r["decision"] != "confirmed":
                continue
            other = _read(db, r["candidate"], "object")
            texts = reviewed_texts.get(other["id"], (anchor["original"], other["original"]))
            matches_review = texts == (anchor["text"], other["text"])
            link = "conflicting_link" if other["id"] in opposed else "confirmed"
            rows.append((other, link, matches_review))
        anchor_current = anchor["text"] == anchor["original"] or any(ok and link == "confirmed" for _, link, ok in rows)
        rows.append((anchor, "reference", anchor_current))
        rows.sort(key=lambda pair: (pair[0]["recording"], pair[0]["start"], pair[0]["id"]))
        dates = {}
        results = []
        for row, link, matches_review in rows:
            recording = row["recording"]
            if recording not in dates:
                dates[recording] = filming_dates.saved_decisions(db, recording)
            support, status, bounds = film_month(db, row, dates[recording])
            if link == "conflicting_link":
                status = link
            elif not matches_review:
                status = "object_label_changed"
            elif state["interval_status"] != "reviewed":
                status = state["interval_status"]
            elif bounds:
                decision = state["decision"]
                status = ("before" if bounds[1] < decision["start_date"] else
                          "after" if bounds[0] > decision["end_date"] else "overlapping_dates")
            results.append({"moment": row, "link": link, "filming_dates": support, "position": status})
        # Before and after must belong to different recordings, even when one tape
        # has multiple scoped filming dates and several reviewed sightings.
        before = {r["moment"]["recording"] for r in results if r["position"] == "before"}
        after = {r["moment"]["recording"] for r in results if r["position"] == "after"}
        complete = bool(before and after and len(before | after) > 1)
        return {"reference": reference, "event": state, "moments": results,
                "status": "before_and_after" if complete else "insufficient_evidence"}
