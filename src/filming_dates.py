"""Record a shared calendar month while retaining both original date observations."""
import calendar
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
    # Quote the original extraction against which the date was identified.
    return {**{k:item[k] for k in ("id","recording","kind","start","end")},
            "text":item["original"], "detail":{k:item["detail"][k] for k in ("frame_id","bbox")
                                               if k in item["detail"]}, "dates":dates}


def state(db, recording):
    if not db.execute("SELECT 1 FROM published WHERE id=?", (recording,)).fetchone():
        raise ValueError("unknown recording")
    items = []
    for row in db.execute(catalog.SELECT + """ WHERE e.recording=? AND e.kind IN ('speech','ocr')
                             ORDER BY e.start,e.id""", (recording,)):
        dates = explicit_dates(row["original"])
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
            sources.append(candidate(original, [row[value]]))
        yield row["recording"], decision(sources[0], row["spoken_date"], sources[1], row["overlay_date"],
                                         row["year"], row["month"])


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


def _view(year, month):
    return {"key":f"{year:04d}-{month:02d}", "label":f"{calendar.month_name[month]} {year:04d}"}


def _has_views(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='saved_month_views'").fetchone()


def views(root):
    with closing(catalog.connect(root)) as db:
        if not _has_views(db):
            return []
        return [_view(*row) for row in db.execute("SELECT year,month FROM saved_month_views ORDER BY year,month")]


def save_view(root, query):
    year, month = _month(query)
    with closing(catalog.connect(root, True)) as db, db:
        db.execute("INSERT OR IGNORE INTO saved_month_views(year,month) VALUES(?,?)", (year,month))
    return _view(year, month)


def search_month(root, query, *, saved=False):
    year, month = _month(query)
    with closing(catalog.connect(root)) as db, db:
        db.execute("BEGIN")
        if saved and (not _has_views(db) or not db.execute(
                "SELECT 1 FROM saved_month_views WHERE year=? AND month=?", (year,month)).fetchone()):
            raise ValueError("unknown saved month view")
        results = [{"recording":key, **item} for key,item in
                   _matching_decisions(db, "r.year=? AND r.month=?", (year,month))]
        return {**_view(year,month), "results":results}


def open_view(root, key):
    return search_month(root, key, saved=True)


def decision(spoken, spoken_date, overlay, overlay_date, year, month):
    return {"precision":"month", "parts":{"year":year,"month":month,"day":None},
            "spoken":{**spoken,"date":spoken_date}, "on_screen":{**overlay,"date":overlay_date}}


def read(root, recording):
    with closing(catalog.connect(root)) as db, db:
        db.execute("BEGIN")
        return state(db, recording)


def review(root, recording, spoken_id, spoken_date, overlay_id, overlay_date, *, remove=False):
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
            dates = explicit_dates(row["original"]) if row else []
            if value not in dates:
                raise ValueError("choose a date from each original observation in the same recording")
            sources.append(candidate(row, [value]))
        if spoken_date[:7] != overlay_date[:7]:
            raise ValueError("the selected observations do not share a month and year")
        shared = date.fromisoformat(spoken_date)
        db.execute("INSERT OR IGNORE INTO filming_month_reviews VALUES(?,?,?,?,?,?,?)",
                   (*args, shared.year, shared.month))
        return decision(sources[0], spoken_date, sources[1], overlay_date, shared.year, shared.month)
