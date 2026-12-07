"""Record a shared calendar month while retaining both original date observations."""
import calendar
import json
from contextlib import closing
from datetime import date
import re

import catalog


MONTHS = {name.lower(): i for i in range(1, 13)
          for name in (calendar.month_name[i], calendar.month_abbr[i])}
MONTH = "(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + ")"
DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
YEAR = r"(\d{4})"
# Require explicit calendar components. Numeric month/day ordering is ambiguous.
NAMED = re.compile(r"\b(" + MONTH + r")\.?\s+" + DAY + r",?\s+" + YEAR + r"\b", re.I | re.ASCII)
REVERSED = re.compile(r"\b" + DAY + r"\s+(" + MONTH + r")\.?,?\s+" + YEAR + r"\b", re.I | re.ASCII)
ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def explicit_dates(text):
    parts = [(int(y), MONTHS[m.lower()], int(d)) for m, d, y in NAMED.findall(text)]
    parts.extend((int(y), MONTHS[m.lower()], int(d)) for d, m, y in REVERSED.findall(text))
    parts.extend((int(y), int(m), int(d)) for y, m, d in ISO.findall(text))
    values = set()
    for y, m, d in parts:
        try:
            values.add(date(y, m, d).isoformat())
        except ValueError:
            continue
    return sorted(values)


def candidate(row, dates):
    item = catalog.unpack(row)
    return {**{k:item[k] for k in ("id","recording","kind","start","end")},
            "text":item["text"], "original":item["original"], "reviewed":item["reviewed"],
            "detail":{k:item["detail"][k] for k in ("frame_id","bbox")
                                               if k in item["detail"]}, "dates":dates}


def state(db, recording):
    if not db.execute("SELECT 1 FROM published WHERE id=?", (recording,)).fetchone():
        raise ValueError("unknown recording")
    items = []
    for row in db.execute(catalog.SELECT + """ WHERE e.recording=? AND e.kind IN ('speech','ocr')
                             ORDER BY e.start,e.id""", (recording,)):
        dates = explicit_dates(row["text"])
        if dates:
            items.append(candidate(row, dates))
    return {"candidates":items, "decisions":saved_decisions(db, recording)}


def saved_decisions(db, recording):
    return [item for _, item in _matching_decisions(db, "r.recording=?", (recording,))]


def _matching_decisions(db, condition, args):
    # Older catalogs can be opened read-only before their first review.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='filming_month_reviews'").fetchone():
        return
    for row in db.execute(f"""SELECT r.* FROM filming_month_reviews r JOIN published p ON r.recording=p.id
                            WHERE {condition} ORDER BY p.path COLLATE NOCASE,r.recording,
                            spoken_id,spoken_date,overlay_id,overlay_date""", args):
        sources = []
        for key, value in (("spoken_id","spoken_date"), ("overlay_id","overlay_date")):
            original = db.execute(catalog.SELECT + " WHERE e.id=?", (row[key],)).fetchone()
            source = candidate(original, [row[value]])
            column = "spoken_text" if key == "spoken_id" else "overlay_text"
            source["review_text"] = row[column] if column in row.keys() and row[column] is not None else source["original"]
            sources.append(source)
        item = decision(sources[0], row["spoken_date"], sources[1], row["overlay_date"], row["year"], row["month"])
        item["source_changed"] = any(s["text"] != s["review_text"] for s in sources)
        if "start_seconds" in row.keys() and row["start_seconds"] is not None:
            item["interval"] = {"start":row["start_seconds"], "end":row["end_seconds"]}
        yield row["recording"], item


def _month(query):
    if not isinstance(query, str):
        raise ValueError("expected a filming month")
    query = query.strip()
    iso = re.fullmatch(r"([0-9]{4})-([0-9]{2})", query)
    if iso:
        year, month = map(int, iso.groups())
    else:
        named = re.fullmatch(r"([A-Za-z]+)\s+([0-9]{4})", query)
        if not named:
            raise ValueError("use a month and year, for example June 1994")
        year, month = int(named[2]), MONTHS.get(named[1].lower(), 0)
    if not (1 <= year <= 9999 and 1 <= month <= 12):
        raise ValueError("invalid filming month")
    return year, month


def _view(year, month, person=None):
    key = f"{year:04d}-{month:02d}"
    label = f"{calendar.month_name[month]} {year:04d}"
    if person is None:
        return {"key":key, "label":label}
    return {"key":f"{key}/person/{person['id']}", "label":f"{label} · {person['name']}",
            "month_label":label, "person":person}


def _has_views(db, table):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()


def _person(db, person_id):
    if person_id is None:
        return None
    if not re.fullmatch(r"[1-9][0-9]{0,18}", str(person_id)):
        raise ValueError("invalid person ID")
    row = db.execute("SELECT id,name FROM people WHERE id=?", (str(person_id),)).fetchone()
    if row is None:
        raise ValueError("unknown person")
    return dict(row)


def views(root):
    with closing(catalog.connect(root)) as db:
        rows = []
        if _has_views(db, "saved_month_views"):
            rows.extend(_view(*row) for row in db.execute("SELECT year,month FROM saved_month_views"))
        if _has_views(db, "saved_person_month_views"):
            for y,m,id_,name in db.execute("""SELECT v.year,v.month,p.id,p.name FROM saved_person_month_views v
                                               JOIN people p ON p.id=v.person_id"""):
                rows.append(_view(y,m,{"id":id_,"name":name}))
        return sorted(rows, key=lambda v:v["key"])


def save_view(root, query, person_id=None):
    year, month = _month(query)
    with closing(catalog.connect(root, True)) as db, db:
        person = _person(db, person_id)
        if person is None:
            db.execute("INSERT OR IGNORE INTO saved_month_views(year,month) VALUES(?,?)", (year,month))
        else:
            db.execute("INSERT OR IGNORE INTO saved_person_month_views(year,month,person_id) VALUES(?,?,?)",
                       (year,month,person["id"]))
    return _view(year, month, person)


def _reviewed_faces(db, recording, person):
    rows = db.execute("""SELECT e.id,e.recording,e.kind,e.start,e.end,
                         json_extract(e.detail,'$.frame_id') AS frame_id,
                         json_extract(e.detail,'$.bbox') AS bbox
                         FROM assignments a JOIN evidence e ON e.id=a.id
                         WHERE a.person=? AND e.recording=? AND e.kind='face' ORDER BY e.start,e.id""",
                      (person["id"],recording))
    result = []
    for row in rows:
        result.append({"id":row["id"], "recording":row["recording"], "kind":row["kind"],
                       "start":row["start"], "end":row["end"], "text":person["name"], "person_id":person["id"],
                       "detail":{"frame_id":row["frame_id"], "bbox":json.loads(row["bbox"]) if row["bbox"] else None}})
    return result


def search_month(root, query, person_id=None, *, saved=False):
    year, month = _month(query)
    with closing(catalog.connect(root)) as db, db:
        db.execute("BEGIN")
        person = _person(db, person_id)
        if saved:
            table = "saved_person_month_views" if person else "saved_month_views"
            where = "year=? AND month=?" + (" AND person_id=?" if person else "")
            args = (year,month,person["id"]) if person else (year,month)
            if not _has_views(db,table) or not db.execute(f"SELECT 1 FROM {table} WHERE {where}",args).fetchone():
                raise ValueError("unknown saved month view")
        condition, args = "r.year=? AND r.month=?", (year,month)
        if person:
            condition += """ AND r.recording IN (SELECT e.recording FROM assignments a
                              JOIN evidence e ON e.id=a.id WHERE a.person=? AND e.kind='face')"""
            args += (person["id"],)
        results = []
        faces = {}
        for key,item in _matching_decisions(db, condition, args):
            if item["source_changed"]:
                continue
            if person:
                if key not in faces:
                    faces[key] = _reviewed_faces(db,key,person)
                matching = faces[key]
                if "interval" in item:
                    bounds = item["interval"]
                    matching = [f for f in matching if bounds["start"] <= f["start"] < bounds["end"]]
                    if not matching:
                        continue
                item["appearances"] = matching
            results.append({"recording":key, **item})
        return {**_view(year,month,person), "results":results}


def open_view(root, key):
    month, sep, person = key.partition("/person/")
    return search_month(root, month, person if sep else None, saved=True)


def decision(spoken, spoken_date, overlay, overlay_date, year, month):
    return {"precision":"month", "parts":{"year":year,"month":month,"day":None},
            "spoken":{**spoken,"date":spoken_date}, "on_screen":{**overlay,"date":overlay_date}}


def read(root, recording):
    with closing(catalog.connect(root)) as db, db:
        db.execute("BEGIN")
        return state(db, recording)


def review(root, recording, spoken_id, spoken_date, overlay_id, overlay_date, start=None, end=None, *, remove=False, expected_texts=None):
    with closing(catalog.connect(root, True)) as db, db:
        args = (recording, spoken_id, spoken_date, overlay_id, overlay_date)
        if remove:
            deleted = db.execute("""DELETE FROM filming_month_reviews WHERE recording=? AND spoken_id=?
                          AND spoken_date=? AND overlay_id=? AND overlay_date=?
                          AND recording IN (SELECT id FROM published)""", args)
            if not deleted.rowcount:
                raise ValueError("unknown filming month decision")
            return {"cleared":True}
        sources = []
        for key, kind, value in ((spoken_id,"speech",spoken_date), (overlay_id,"ocr",overlay_date)):
            row = db.execute(catalog.SELECT + " WHERE e.id=? AND e.kind=? AND e.recording=?",
                             (key, kind, recording)).fetchone()
            dates = explicit_dates(row["text"]) if row else []
            if value not in dates:
                raise ValueError("choose a date from each current observation in the same recording")
            sources.append(candidate(row, [value]))
        texts = [s["text"] for s in sources]
        if expected_texts is not None and expected_texts != texts:
            raise ValueError("the selected date evidence has changed")
        if spoken_date[:7] != overlay_date[:7]:
            raise ValueError("the selected observations do not share a month and year")
        shared = date.fromisoformat(spoken_date)
        if start is not None or end is not None:
            try:
                start, end = float(start), float(end)
            except (TypeError, ValueError):
                raise ValueError("enter both interval bounds in seconds") from None
            duration = db.execute("SELECT duration FROM published WHERE id=?", (recording,)).fetchone()[0]
            if not 0 <= start < end <= duration or not all(
                    start <= s["start"] < end and s["end"] <= end for s in sources):
                raise ValueError("interval must include both source moments and fit the recording")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(filming_month_reviews)")}
        if "spoken_text" not in columns:
            db.execute("ALTER TABLE filming_month_reviews ADD COLUMN spoken_text TEXT")
            db.execute("ALTER TABLE filming_month_reviews ADD COLUMN overlay_text TEXT")
        db.execute("""INSERT INTO filming_month_reviews(recording,spoken_id,spoken_date,overlay_id,overlay_date,
                   year,month,start_seconds,end_seconds,spoken_text,overlay_text) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(recording,spoken_id,spoken_date,overlay_id,overlay_date) DO UPDATE SET
                   start_seconds=coalesce(excluded.start_seconds,start_seconds),
                   end_seconds=coalesce(excluded.end_seconds,end_seconds),
                   spoken_text=excluded.spoken_text,overlay_text=excluded.overlay_text""",
                   (*args,shared.year,shared.month,start,end,*texts))
        return next(d for d in saved_decisions(db, recording)
                    if (d["spoken"]["id"],d["spoken"]["date"],d["on_screen"]["id"],d["on_screen"]["date"]) == args[1:])
