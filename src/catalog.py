"""Promoted evidence, owner corrections and retrieval across recordings."""
from contextlib import closing
from fractions import Fraction
from functools import cache
import json
import math
from pathlib import Path
import sqlite3
import tempfile
import hashlib

from claims import source_kind, speech_focus, speech_candidate
from staging import atomic_json, checked_job, digest, inference, job_dir, job_writer, load

SCHEMA = """
CREATE TABLE recordings(id TEXT PRIMARY KEY, sha TEXT UNIQUE, path TEXT, duration REAL, media TEXT);
CREATE TABLE evidence(id TEXT PRIMARY KEY, recording TEXT REFERENCES recordings(id),
    kind TEXT, start REAL, end REAL, original TEXT, detail TEXT);
CREATE INDEX by_time ON evidence(recording,start);
CREATE TABLE corrections(id TEXT PRIMARY KEY REFERENCES evidence(id), text TEXT);
CREATE VIRTUAL TABLE words USING fts5(id UNINDEXED,text);
CREATE TABLE people(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE assignments(id TEXT PRIMARY KEY REFERENCES evidence(id), person INTEGER REFERENCES people(id));
"""


def connect(root, write=False):
    path = root / "catalog.sqlite"
    if write:
        root.mkdir(parents=True, exist_ok=True)
    uri = path.resolve().as_uri() + ("?mode=rwc" if write else "?mode=ro")
    db = sqlite3.connect(uri, uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        if write:
            db.execute("BEGIN IMMEDIATE")
        app = db.execute("PRAGMA application_id").fetchone()[0]
        if write and app == 0 and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)
            db.execute("PRAGMA application_id=1196512050")
        elif app != 1196512050:
            raise ValueError("unrecognized library")
        if write:
            db.execute("CREATE TABLE IF NOT EXISTS withdrawn(recording TEXT PRIMARY KEY REFERENCES recordings(id))")
            db.execute("""CREATE TABLE IF NOT EXISTS filming_month_reviews(
                recording TEXT NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
                spoken_id TEXT NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,
                spoken_date TEXT NOT NULL,
                overlay_id TEXT NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,
                overlay_date TEXT NOT NULL,
                year INTEGER NOT NULL CHECK(year BETWEEN 1 AND 9999),
                month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),
                PRIMARY KEY(recording,spoken_id,spoken_date,overlay_id,overlay_date))""")
            columns = {r["name"] for r in db.execute("PRAGMA table_info(filming_month_reviews)")}
            if "start_seconds" not in columns:
                db.execute("ALTER TABLE filming_month_reviews ADD COLUMN start_seconds REAL")
                db.execute("ALTER TABLE filming_month_reviews ADD COLUMN end_seconds REAL")
            db.execute("""CREATE INDEX IF NOT EXISTS reviewed_month_lookup
                          ON filming_month_reviews(year,month,recording)""")
            db.execute("""CREATE TABLE IF NOT EXISTS saved_month_views(
                year INTEGER NOT NULL CHECK(year BETWEEN 1 AND 9999),
                month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),
                PRIMARY KEY(year,month))""")
            db.execute("""CREATE TABLE IF NOT EXISTS saved_person_month_views(
                year INTEGER NOT NULL CHECK(year BETWEEN 1 AND 9999),
                month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),
                person_id INTEGER NOT NULL REFERENCES people(id) ON DELETE CASCADE,
                PRIMARY KEY(year,month,person_id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS identity_history(
                revision INTEGER PRIMARY KEY, evidence TEXT NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,
                previous INTEGER REFERENCES people(id), person INTEGER REFERENCES people(id),
                undo_of INTEGER UNIQUE REFERENCES identity_history(revision) ON DELETE CASCADE)""")
            db.execute("CREATE INDEX IF NOT EXISTS identity_by_evidence ON identity_history(evidence,revision)")
            db.execute("CREATE INDEX IF NOT EXISTS assignments_by_person ON assignments(person,id)")
            db.execute("""CREATE TABLE IF NOT EXISTS sighting_reviews(
                reference TEXT NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,
                candidate TEXT NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,
                decision TEXT NOT NULL CHECK(decision IN ('confirmed','rejected')),
                PRIMARY KEY(reference,candidate))""")
        hidden=db.execute("SELECT 1 FROM sqlite_master WHERE name='withdrawn' AND type='table'").fetchone()
        where=" WHERE id NOT IN (SELECT recording FROM withdrawn)" if hidden else ""
        db.execute("CREATE TEMP VIEW published AS SELECT * FROM recordings"+where)
        return db
    except Exception:
        db.close()
        raise


def observations(folder, job):
    meta = load(folder / "media.json")
    origin = float(meta["format"].get("start_time", 0))
    total = float(meta["format"]["duration"])
    def record(kind, idx, start, end, text, detail):
        return (f"{job['id']}:{kind}:{idx}",job["id"],kind,start,end,text,json.dumps(detail))
    if "scenes" in job["stages"]:
        for i,scene in enumerate(load(folder/"scenes.json")["intervals"]):
            yield record("scene",i,scene["start"],scene["end"],"",{"basis":"visual cut"})
    if "document" in job["stages"]:
        for i,page in enumerate(load(folder/"document.json")["pages"],1):
            yield record("page",i,0,0,page.strip(),{"page":i})
    turns = []
    if "speakers" in job["stages"]:
        speakers = load(folder / "speakers.json")
        for item in speakers.get("voices",[]):
            offset = speakers["start"] - origin
            yield record("voice",item["speaker"],item["start"]+offset,item["end"]+offset,
                         f"Speaker {item['speaker']}",item)
        for i, segment in enumerate(speakers["segments"]):
            offset = speakers["start"] - origin
            a, b = segment["start"] + offset, segment["end"] + offset
            label = f"Speaker {segment['speaker']}"
            turns.append((a, b, label))
            yield record("speaker_turn", i, a, b, label, {"scope":"recording", "stream":speakers["stream"]})
    speech = load(folder / "speech.json") if "speech" in job["stages"] else {"segments":[]}
    for i, seg in enumerate(speech["segments"]):
        delta = speech["start"] - origin
        yield record("speech",i,delta+seg["start"],delta+seg["end"],seg["text"],
                     {**seg, "stream":speech["stream"],"clock_offset":delta,
                      "overlapping_speakers":sorted({label for a,b,label in turns
                          if a < delta+seg["end"] and b > delta+seg["start"]})})
    if "sound" in job["stages"]:
        sound=load(folder/"sound.json")
        for i,item in enumerate(sound["intervals"]):
            delta=sound["start"]-origin
            yield record("sound",i,item["start"]+delta,item["end"]+delta,"",{"rms":item["rms"]})
    if "ocr" not in job["stages"]:
        return
    with closing(sqlite3.connect((folder/"ocr.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
        times = {}
        for id_, pts, clock, stream in db.execute("SELECT id,pts,time_base,stream FROM frames ORDER BY pts"):
            t = float(pts*Fraction(clock)) - origin
            times[id_] = t
            yield record("frame",id_,t,t,"",{"frame_id":id_,"pts":pts,"time_base":clock,"stream":stream})
        for row, text, id_, box, score in db.execute("SELECT rowid,text,frame_id,bbox,score FROM regions"):
            yield record("ocr",row,times[id_],times[id_],text,
                         {"frame_id":id_,"bbox":json.loads(box),"score":score})
        if "perception" in job["stages"]:
            for i, item in enumerate(load(folder/"perception.json")["observations"]):
                kind = item["kind"]
                yield record(kind,i,times[item["frame_id"]],times[item["frame_id"]],item["text"],item)
        if "caption" in job["stages"]:
            for item in load(folder/"caption.json")["observations"]:
                idx=item["frame_id"]
                yield record("caption",idx,times[idx],times[idx],item["text"],{"frame_id":idx})
        if "tracks" in job["stages"]:
            tracks=load(folder/"tracks.json")
            for i,group in enumerate(tracks["groups"]):
                members=group["members"]
                yield record("track",i,times[members[0]["frame"]],times[members[-1]["frame"]],group["label"],
                             {"basis":tracks["method"],"frame_id":members[0]["frame"],
                              "observations":[f"{job['id']}:object:{m['object']}" for m in members]})


def promote(root, key):
    with job_writer(root, key) as folder:
        if folder.with_suffix(".removing").exists():
            raise ValueError("recording removal in progress")
        return promote_locked(root, key)


def promote_locked(root, key):
    folder, job = checked_job(root, key)
    meta = load(folder/"media.json")
    with closing(connect(root, True)) as db, db:
        if db.execute("SELECT 1 FROM recordings WHERE id=?", (key,)).fetchone():
            restored=db.execute("DELETE FROM withdrawn WHERE recording=?",(key,)).rowcount
            return {"id":key,"already_promoted":not restored,"restored":bool(restored)}
        db.execute("INSERT INTO recordings VALUES(?,?,?,?,?)",
                   (key,job["source_sha"],job["source"],float(meta["format"]["duration"]),json.dumps(meta)))
        db.executemany("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)", observations(folder, job))
        db.execute("INSERT INTO words SELECT id,original FROM evidence WHERE recording=? AND original<>''",(key,))
        n = db.execute("SELECT count(*) FROM evidence WHERE recording=?", (key,)).fetchone()[0]
    return {"id":key,"evidence":n}


SELECT = """SELECT e.id,e.recording,e.kind,e.start,e.end,e.original,
    coalesce(c.text,e.original) AS text,c.id IS NOT NULL AS reviewed,e.detail
    FROM evidence e JOIN published p ON p.id=e.recording LEFT JOIN corrections c ON c.id=e.id """


def unpack(row):
    result = dict(row)
    result["detail"] = json.loads(result["detail"])
    result["reviewed"] = bool(result["reviewed"])
    result["source_kind"] = source_kind(result["kind"])
    result["review_state"] = ("owner_created" if result["kind"] == "event" else
                              "owner_corrected" if result["reviewed"] else "unreviewed")
    return result


def find(root, query):
    if not query.strip():
        raise ValueError("empty query")
    if not (root/"catalog.sqlite").exists():
        return []
    with closing(connect(root)) as db:
        phrase = '"' + query.replace('"','""') + '"'
        return [unpack(r) for r in db.execute(SELECT +
            " JOIN words w ON w.id=e.id WHERE words MATCH ? ORDER BY rank,e.start,e.id LIMIT 100",(phrase,))]


def recordings(root):
    with closing(connect(root)) as db:
        return [dict(r) for r in db.execute("SELECT id,sha,path,duration,coalesce(json_extract(media,'$.type'),'video') AS type FROM published ORDER BY path")]


def timeline(root, key):
    with closing(connect(root)) as db:
        if not db.execute("SELECT 1 FROM published WHERE id=?",(key,)).fetchone():
            raise ValueError("unknown recording")
        return [unpack(r) for r in db.execute(SELECT+" WHERE e.recording=? ORDER BY e.start,e.kind,e.id",(key,))]


def correct(root, id_, text, expected_text=None):
    with closing(connect(root,True)) as db, db:
        row = db.execute(SELECT+" WHERE e.id=?", (id_,)).fetchone()
        if not row or row["kind"] not in ("speech","ocr","caption","object","event","page"):
            raise ValueError("unknown or ineligible text observation")
        if expected_text is not None and row["text"] != expected_text:
            raise ValueError("text changed since it was opened")
        db.execute("INSERT INTO corrections VALUES(?,?) ON CONFLICT(id) DO UPDATE SET text=excluded.text",(id_,text))
        db.execute("DELETE FROM words WHERE id=?",(id_,))
        if text.strip():
            db.execute("INSERT INTO words VALUES(?,?)",(id_,text))
    return {"id":id_,"reviewed":True}


def reindex(root):
    with closing(connect(root,True)) as db, db:
        db.execute("DELETE FROM words")
        db.execute("""INSERT INTO words SELECT e.id,coalesce(c.text,e.original) FROM evidence e
            LEFT JOIN corrections c ON c.id=e.id WHERE coalesce(c.text,e.original)<>''""")
        return {"indexed":db.execute("SELECT count(*) FROM words").fetchone()[0]}


def relink(root,key,path):
    path = Path(path).resolve(strict=True)
    with closing(connect(root,True)) as db, db:
        row = db.execute("SELECT sha FROM recordings WHERE id=?",(key,)).fetchone()
        if not row or digest(path) != row[0]:
            raise ValueError("source hash mismatch")
        db.execute("UPDATE recordings SET path=? WHERE id=?",(str(path),key))
    return {"id":key,"path":str(path)}


def similar(root, query, sound=False):
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp)/"query.json"
        inference("sound-query" if sound else "query",query,output)
        vector = load(output)
    results = []
    for item in recordings(root):
        folder = job_dir(root,item["id"])
        asset = folder/("sound.json" if sound else "vision.json")
        if not asset.exists():
            continue
        data = load(asset)
        for i,frame in enumerate(data["intervals" if sound else "frames"]):
            score = sum(a*b for a,b in zip(vector,frame["vector"],strict=True))
            suffix = f"sound:{i}" if sound else f"frame:{frame['frame_id']}"
            results.append((score,f"{item['id']}:{suffix}"))
    with closing(connect(root)) as db:
        return [{"score":score,**unpack(db.execute(SELECT+" WHERE e.id=?",(id_,)).fetchone())}
                for score,id_ in sorted(results,reverse=True)[:20]]


def person(root,name):
    if not name.strip():
        raise ValueError("a reviewed name is required")
    with closing(connect(root,True)) as db, db:
        key=db.execute("INSERT INTO people(name) VALUES(?)",(name.strip(),)).lastrowid
    return {"person_id":key,"name":name.strip()}


def people(root):
    with closing(connect(root)) as db:
        return [dict(r) for r in db.execute("""SELECT p.id,p.name,count(a.id) AS appearances
            FROM people p LEFT JOIN (SELECT assignments.* FROM assignments JOIN evidence USING(id)
            JOIN published ON published.id=evidence.recording) a ON a.person=p.id GROUP BY p.id ORDER BY p.name,p.id""")]


def _identity(db, evidence):
    row = db.execute("""SELECT a.person FROM evidence e JOIN published p ON p.id=e.recording
        LEFT JOIN assignments a ON a.id=e.id WHERE e.id=? AND e.kind IN ('face','voice')""",(evidence,)).fetchone()
    if row is None:
        raise ValueError("choose a published face or voice")
    history = []
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='identity_history'").fetchone():
        history = [dict(h) for h in db.execute("""SELECT h.revision,h.previous,h.person,h.undo_of,
            p.name FROM identity_history h LEFT JOIN people p ON p.id=h.person
            WHERE h.evidence=? ORDER BY h.revision DESC""",(evidence,))]
    undone = {h["undo_of"] for h in history if h["undo_of"] is not None}
    undo = next((h for h in history if h["undo_of"] is None and h["revision"] not in undone), None)
    return {"person":row[0], "revision":history[0]["revision"] if history else 0,
            "history":history, "undo":undo}


def identity(root, evidence):
    with closing(connect(root)) as db, db:
        db.execute("BEGIN")
        state = _identity(db,evidence)
        state["people"] = [dict(p) for p in db.execute("SELECT id,name FROM people ORDER BY name,id")]
        return state


def assign(root, evidence, person_id, *, revision=None, new_name=None, undo=False):
    with closing(connect(root,True)) as db, db:
        current = _identity(db,evidence)
        if revision is not None and current["revision"] != revision:
            raise ValueError("this identity has changed")
        target = None
        reverted = None
        if undo:
            prior = current["undo"]
            if prior is None:
                raise ValueError("no assignment to undo")
            target, reverted = prior["previous"], prior["revision"]
        elif new_name is not None:
            if not isinstance(new_name,str) or not new_name.strip():
                raise ValueError("a reviewed name is required")
            target = db.execute("INSERT INTO people(name) VALUES(?)",(new_name.strip(),)).lastrowid
        elif person_id != "unknown":
            row = db.execute("SELECT id FROM people WHERE id=?",(person_id,)).fetchone()
            if row is None:
                raise ValueError("unknown person")
            target = row[0]
        if target != current["person"]:
            if target is None:
                db.execute("DELETE FROM assignments WHERE id=?",(evidence,))
            else:
                db.execute("""INSERT INTO assignments VALUES(?,?) ON CONFLICT(id)
                    DO UPDATE SET person=excluded.person""",(evidence,target))
            db.execute("INSERT INTO identity_history(evidence,previous,person,undo_of) VALUES(?,?,?,?)",
                       (evidence,current["person"],target,reverted))
    if revision is None and not undo and new_name is None:
        return {"id":evidence,"person":person_id}
    return {"id":evidence,"person":target if target is not None else "unknown"}


def appearances(root,person_id):
    with closing(connect(root)) as db:
        return [unpack(r) for r in db.execute(SELECT+
            " JOIN assignments a ON a.id=e.id WHERE a.person=? ORDER BY e.recording,e.start",(int(person_id),))]


@cache
def voice_review_policy():
    return load(Path(__file__).with_name("voice-review.json"))


def centered_voice(vector, center):
    residual = [x - mean for x,mean in zip(vector,center,strict=True)]
    length = math.sqrt(sum(x*x for x in residual))
    if not length:
        return None
    return [x/length for x in residual]


def matches(root,id_,*,voice_suggestions=False):
    with closing(connect(root)) as db:
        db.execute("BEGIN")
        source=db.execute("SELECT detail,kind,recording FROM evidence JOIN published ON published.id=evidence.recording WHERE evidence.id=? AND kind IN ('face','voice')",(id_,)).fetchone()
        if not source or (voice_suggestions and source["kind"] != "voice"):
            raise ValueError("unknown face or voice")
        source_detail=json.loads(source["detail"])
        reference=source_detail["vector"]
        if voice_suggestions:
            policy = voice_review_policy()
            reference = centered_voice(reference, policy["center"])
            verifier = source_detail.get("ecapa_v1")
        ranked=[]
        best_by_recording={}
        condition = "e.recording<>?" if voice_suggestions else "e.id<>?"
        excluded = source["recording"] if voice_suggestions else id_
        for row in db.execute(SELECT+" WHERE e.kind=? AND "+condition,(source["kind"],excluded)):
            item=unpack(row)
            vector=item["detail"].pop("vector")
            verification=item["detail"].pop("ecapa_v1",None)
            query=reference
            if voice_suggestions:
                if verifier is not None and verification is not None:
                    method,minimum = "ecapa_v1",policy["ecapa_minimum_cosine"]
                    query,vector = verifier,verification
                else:
                    method,minimum = "wespeaker_centered",policy["minimum_cosine"]
                    vector = centered_voice(vector, policy["center"])
                if query is None or vector is None:
                    continue
            score=sum(a*b for a,b in zip(query,vector,strict=True))
            hit={"similarity":score,**item}
            if not voice_suggestions:
                ranked.append(hit)
            elif score >= minimum:
                hit["method"]=method
                key=item["recording"]
                # Prefer the verification model when available. Its score and the
                # legacy score have separate scales.
                order=(method!="ecapa_v1",-score,item["start"],item["id"])
                if key not in best_by_recording or order < best_by_recording[key][0]:
                    best_by_recording[key]=(order,hit)
        if voice_suggestions:
            return [hit for _,hit in sorted(best_by_recording.values(),key=lambda pair:pair[0])[:20]]
        return sorted(ranked,key=lambda r:-r["similarity"])[:20]


def sighting_reviews(db, where="", args=()):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='sighting_reviews'").fetchone():
        return []
    return db.execute("""
        SELECT s.reference, s.candidate, s.decision
        FROM sighting_reviews s
        JOIN evidence a ON a.id=s.reference JOIN published pa ON pa.id=a.recording
        JOIN evidence b ON b.id=s.candidate JOIN published pb ON pb.id=b.recording
    """ + where + " ORDER BY s.reference,s.candidate", args).fetchall()


def export(root,key):
    import filming_dates
    import history
    with closing(connect(root)) as db:
        db.execute("BEGIN")
        row=db.execute("SELECT id,sha,duration,media FROM published WHERE id=?",(key,)).fetchone()
        if not row:
            raise ValueError("unknown recording")
        labels=[dict(r) for r in db.execute("""SELECT a.id AS evidence,p.id AS person,p.name
            FROM assignments a JOIN people p ON p.id=a.person JOIN evidence e ON e.id=a.id
            WHERE e.recording=?""",(key,))]
        sightings = [dict(pair) for pair in sighting_reviews(db, " WHERE a.recording=? OR b.recording=?", (key,key))]
        dates = filming_dates.saved_decisions(db,key)
        events = history.export_reviews(db,key)
        observations = [unpack(r) for r in db.execute(SELECT+
            " WHERE e.recording=? ORDER BY e.start,e.kind,e.id",(key,))]
    return {"schema":1,"recording":dict(row),"timeline":observations,"reviewed_people":labels,
            "sighting_reviews":sightings,"filming_dates":dates,"owner_event_reviews":events}


def withdraw(root,key):
    """Hide one publication atomically, retaining its evidence and owner corrections."""
    with closing(connect(root,True)) as db, db:
        if not db.execute("SELECT 1 FROM recordings WHERE id=?",(key,)).fetchone():
            raise ValueError("unknown recording")
        db.execute("INSERT OR IGNORE INTO withdrawn VALUES(?)",(key,))
    return {"withdrawn":key}


def forget(root, key, expected_sha):
    """Remove one recording and its owned artifacts. A durable marker supports retry."""
    with job_writer(root, key) as folder:
        marker = folder.with_suffix(".removing")
        if marker.resolve() != marker:
            raise ValueError("invalid removal marker")
        if marker.exists():
            intent = load(marker)
        else:
            _, job = checked_job(root, key)
            intent = {"sha":job["source_sha"], "files":[s["file"] for s in job["stages"].values()]}
        if intent["sha"] != expected_sha:
            raise ValueError("source hash mismatch")
        allowed = {"job.json", "writer.sqlite", "ocr.sqlite"} | {
            name+".json" for name in ("media","speech","vision","perception","caption","sound",
                                      "speakers","scenes","tracks","text","document")}
        owned = set(intent["files"]) | {"job.json","writer.sqlite"}
        if not owned <= allowed:
            raise ValueError("unrecognized evidence filename")
        files = list(folder.iterdir()) if folder.exists() else []
        if any(f.name not in owned or f.resolve()!=f or not f.is_file() for f in files):
            raise ValueError("unrecognized file in job directory")
        with closing(connect(root,True)) as db, db:
            row = db.execute("SELECT sha FROM recordings WHERE id=?", (key,)).fetchone()
            if row and row[0] != expected_sha:
                raise ValueError("catalog source hash mismatch")
            if not marker.exists():
                atomic_json(marker, intent)
            rows = "SELECT id FROM evidence WHERE recording=?"
            for table in ("words","assignments","corrections"):
                db.execute(f"DELETE FROM {table} WHERE id IN ({rows})",(key,))
            for table in ("evidence","withdrawn"):
                db.execute(f"DELETE FROM {table} WHERE recording=?",(key,))
            db.execute("DELETE FROM recordings WHERE id=?",(key,))
        for f in files:
            f.unlink()
        if folder.exists():
            folder.rmdir()
        marker.unlink()
    return {"removed":key}


def encode_texts(rows):
    with tempfile.TemporaryDirectory() as tmp:
        inp, out = Path(tmp)/"input.json", Path(tmp)/"out.json"
        inp.write_text(json.dumps(rows), encoding="utf-8")
        inference("text", inp, out)
        return load(out)["items"]


def semantic(root, query, *, speech_only=False, query_vector=None, alternatives=False):
    if not query.strip():
        raise ValueError("empty query")
    if not (root/"catalog.sqlite").exists():
        return []
    index = []
    changes = []
    with closing(connect(root)) as db:
        db.execute("BEGIN")
        for recording, in db.execute("SELECT id FROM published"):
            asset = job_dir(root, recording)/"text.json"
            if not asset.exists():
                continue
            eligible = None
            if speech_only:
                eligible = {r[0] for r in db.execute(
                    "SELECT id FROM evidence WHERE recording=? AND kind='speech'", (recording,))}
                if not eligible:
                    continue
            edits = dict(db.execute("""SELECT c.id,c.text FROM corrections c JOIN evidence e ON e.id=c.id
                                      WHERE e.recording=?""", (recording,)))
            index.extend(item for item in load(asset)["items"]
                         if item["id"] not in edits and (eligible is None or item["id"] in eligible))
            changes.extend({"id":key, "text":text} for key,text in edits.items()
                           if text.strip() and (eligible is None or key in eligible))
        if not index and not changes:
            return []
        if query_vector is None:
            focus = speech_focus(query) if speech_only else query
            query_item, *updated = encode_texts([{"id":None,"text":focus}, *changes])
            query_vector = query_item["vector"]
        else:
            updated = encode_texts(changes) if changes else []
        ranked = ((sum(a*b for a,b in zip(query_vector,item["vector"],strict=True)),item["id"],item.get("text",""))
                  for item in index+updated)
        if speech_only:
            ranked = speech_candidate(query, ranked, alternatives=alternatives)
        else:
            ranked = sorted(ranked, reverse=True)[:20]
        return [{"score":score, **unpack(db.execute(SELECT+" WHERE e.id=?", (key,)).fetchone())}
                for score,key,_ in ranked]



def ask(root,query):
    from claims import answer
    return answer(root,query)


def related(root, evidence_id):
    """Return the visual scene(s) covering an observation and their cited evidence."""
    with closing(connect(root)) as db:
        row = db.execute(SELECT+" WHERE e.id=?", (evidence_id,)).fetchone()
        if row is None:
            raise ValueError("unknown observation")
        scenes = db.execute(SELECT + """ WHERE e.recording=? AND e.kind='scene'
            AND e.end>? AND (e.start<? OR e.start=?) ORDER BY e.start""",
            (row["recording"],row["start"],row["end"],row["start"])).fetchall()
        groups = []
        for scene in scenes:
            rows = db.execute(SELECT + """ WHERE e.recording=? AND e.kind<>'scene'
                AND e.start<? AND (e.end>? OR e.start=?) ORDER BY e.start,e.kind,e.id""",
                (row["recording"],scene["end"],scene["start"],scene["start"]))
            groups.append({"scene":scene["id"],"observations":[r["id"] for r in rows]})
        return {"observation":evidence_id,"scenes":groups}


def event(root,label,*citations):
    citations=sorted(set(citations))
    label=label.strip()
    if not label or not citations:
        raise ValueError("a reviewed event needs a title and source observations")
    with closing(connect(root,True)) as db, db:
        rows=[db.execute(SELECT+" WHERE e.id=?",(key,)).fetchone() for key in citations]
        if any(row is None or row["kind"]=="event" for row in rows):
            raise ValueError("event citation must be a published source observation")
        recording=rows[0]["recording"]
        if any(r["recording"]!=recording for r in rows):
            raise ValueError("event citations must belong to the same recording")
        suffix=hashlib.sha256(json.dumps([label,citations]).encode()).hexdigest()
        key=f"{recording}:event:{suffix}"
        if not db.execute("SELECT 1 FROM evidence WHERE id=?",(key,)).fetchone():
            detail=json.dumps({"citations":citations,"basis":"owner review"})
            db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?)",
                       (key,recording,"event",min(r["start"] for r in rows),max(r["end"] for r in rows),label,detail))
            db.execute("INSERT INTO corrections VALUES(?,?)",(key,label))
            db.execute("INSERT INTO words VALUES(?,?)",(key,label))
        return unpack(db.execute(SELECT+" WHERE e.id=?",(key,)).fetchone())
