"""Loopback reader with an opt-in, same-origin sighting review operation."""
from contextlib import closing
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import threading
from urllib.parse import urlsplit,parse_qs
import catalog
import sightings
import filming_dates
import sequence
import history
from staging import job_dir


def serve(root, port="0", *, review_enabled=False):
    cache = {}
    guard = threading.Lock()
    speech_worker = threading.Lock()

    @lru_cache(maxsize=32)
    def query_vector(query):
        return catalog.encode_texts([{"id":None,"text":query}])[0]["vector"]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def send(self, content, mime, code=200):
            self.send_response(code)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(content)))
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            path, params = urlsplit(self.path).path, parse_qs(urlsplit(self.path).query)
            try:
                if path=="/":
                    return self.send(Path(__file__).with_name("reader.html").read_bytes(),"text/html; charset=utf-8")
                if path in ("/filming-dates.js","/history.js","/sequence.js","/evidence.js"):
                    return self.send(Path(__file__).with_name(path[1:]).read_bytes(),"text/javascript; charset=utf-8")
                if path == "/sequence-scopes":
                    value = sequence.scopes(root)
                elif path == "/sequence":
                    try:
                        value = sequence.compare(root,params["a"][0],params["b"][0],
                            params.get("recording",[None])[0],params.get("start",[None])[0],params.get("end",[None])[0])
                    except (KeyError, ValueError):
                        return self.send_error(400,"Invalid sequence query")
                elif path == "/history-options":
                    value = {**history.options(root), "can_review":review_enabled}
                elif path == "/history-event":
                    value = history.read_event(root,params["id"][0])
                elif path == "/history-compare":
                    value = history.compare(root,params["reference"][0],params["event"][0])
                elif path=="/recordings":
                    value=[{"id":r["id"],"name":Path(r["path"]).name,"duration":r["duration"],"type":r["type"]} for r in catalog.recordings(root)]
                elif path=="/find":
                    value=catalog.find(root,params["q"][0])
                elif path in ("/similar-speech","/ask"):
                    # A different website must not be able to launch the local model.
                    if self.headers.get("Sec-Fetch-Site") not in (None, "none", "same-origin") or (
                            self.headers.get("Origin") not in (None, "http://"+self.headers["Host"])):
                        return self.send_error(403)
                    query = params.get("q", [""])[0].strip()
                    if not query or len(query) > 512:
                        return self.send_error(400, "Use a phrase of up to 512 characters")
                    if not speech_worker.acquire(blocking=False):
                        return self.send_error(503, "Spoken search is busy")
                    try:
                        if path == "/ask":
                            value = catalog.ask(root,query)
                        else:
                            value = catalog.semantic(root, query, speech_only=True,
                                                     query_vector=query_vector(catalog.speech_focus(query)))
                    except (KeyError, OSError, subprocess.CalledProcessError):
                        return self.send_error(503, "Local spoken search unavailable")
                    finally:
                        speech_worker.release()
                elif path == "/observation":
                    with closing(catalog.connect(root)) as db:
                        row = db.execute(catalog.SELECT + " WHERE e.id=?", (params["id"][0],)).fetchone()
                        if row is None:
                            return self.send_error(404,"Moment unavailable")
                        value = catalog.unpack(row)
                elif path=="/timeline":
                    value=catalog.timeline(root,params["id"][0])
                elif path=="/identity":
                    value={**catalog.identity(root,params["id"][0]),"can_review":review_enabled}
                elif path=="/voice-suggestions":
                    value=catalog.matches(root,params["id"][0],voice_suggestions=True)
                elif path=="/filming-dates":
                    value={**filming_dates.read(root,params["id"][0]), "can_review":review_enabled}
                elif path=="/find-month":
                    try:
                        value=filming_dates.search_month(root,params["q"][0],params.get("person",[None])[0])
                    except ValueError:
                        return self.send_error(400,"Use a month and year")
                elif path=="/month-views":
                    value={"views":filming_dates.views(root), "people":catalog.people(root), "can_save":review_enabled}
                elif path=="/open-month-view":
                    value=filming_dates.open_view(root,params["key"][0])
                elif path=="/sightings":
                    value=sightings.candidates(root,params["id"][0])
                elif path=="/sighting-references":
                    value={"items":sightings.references(root),"can_review":review_enabled}
                elif path=="/source":
                    return self.source(params["id"][0])
                elif path=="/frame":
                    key, idx = params["id"][0], int(params["frame"][0])
                    with closing(catalog.connect(root)) as catalog_db:
                        if not catalog_db.execute("SELECT 1 FROM published WHERE id=?",(key,)).fetchone():
                            raise ValueError("unknown recording")
                    uri = (job_dir(root,key)/"ocr.sqlite").as_uri()+"?mode=ro"
                    with closing(sqlite3.connect(uri,uri=True)) as db:
                        blob, sha = db.execute("SELECT png,png_sha FROM frames WHERE id=?",(idx,)).fetchone()
                    if hashlib.sha256(blob).hexdigest()!=sha:
                        raise ValueError("frame checksum mismatch")
                    return self.send(blob,"image/png")
                else:
                    return self.send_error(404)
                self.send(json.dumps(value).encode(),"application/json")
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
                pass
            except (KeyError,ValueError,TypeError,FileNotFoundError,sqlite3.Error):
                self.send_error(404,"Evidence unavailable")
            except subprocess.CalledProcessError:
                self.send_error(503,"Object crop comparison unavailable")

        def do_POST(self):
            host=f"127.0.0.1:{self.server.server_port}"
            if (not review_enabled or self.headers.get("Host") != host
                    or self.headers.get("Origin") != "http://" + host):
                return self.send_error(403)
            if self.path not in ("/review-sighting","/review-month","/clear-month","/save-month-view","/review-identity",
                                  "/correct-text","/history-event","/history-review"):
                return self.send_error(404)
            if self.headers.get_content_type() != "application/json":
                return self.send_error(415)
            try:
                size=int(self.headers.get("Content-Length","0"))
                limit = 32768 if self.path in ("/history-review","/history-event","/correct-text","/review-month","/clear-month","/review-sighting") else 2048
                if not 0 < size <= limit:
                    return self.send_error(413)
                item=json.loads(self.rfile.read(size))
                if self.path == "/correct-text":
                    if not all(isinstance(item.get(k),str) for k in ("id","text","expected_text")):
                        raise ValueError("Invalid correction")
                    result = catalog.correct(root,item["id"],item["text"],expected_text=item["expected_text"])
                elif self.path == "/history-event":
                    if not isinstance(item["citations"],list) or not isinstance(item["label"],str) or not item["label"].strip():
                        raise ValueError("Invalid event")
                    result = catalog.event(root,item["label"],*item["citations"])
                elif self.path == "/history-review":
                    result = history.review(root,**item)
                elif self.path == "/review-identity":
                    revision = item["revision"]
                    if type(revision) is not int:
                        raise ValueError("missing revision")
                    result = catalog.assign(root,item["id"],item.get("person"),revision=revision,
                                            new_name=item.get("name"),undo=item.get("undo") is True)
                elif self.path == "/review-sighting":
                    result=sightings.review(root,item["reference"],item["candidate"],item["decision"],expected_texts=item.get("expected_texts"))
                elif self.path == "/save-month-view":
                    result=filming_dates.save_view(root,item["query"],item.get("person"))
                else:
                    result=filming_dates.review(root,item["recording"],item["spoken_id"],item["spoken_date"],
                                                item["overlay_id"],item["overlay_date"],item.get("start"),item.get("end"),
                                                remove=self.path=="/clear-month",expected_texts=item.get("expected_texts"))
                self.send(json.dumps(result).encode(),"application/json")
            except (ValueError,KeyError,TypeError):
                self.send_error(400,"Invalid review")
            except sqlite3.Error:
                self.send_error(503,"Review could not be saved")

        def source(self,key):
            with closing(catalog.connect(root)) as db:
                row=db.execute("SELECT path,sha FROM published WHERE id=?",(key,)).fetchone()
            if row is None:
                raise ValueError("unknown recording")
            path=Path(row["path"])
            with path.open("rb") as f:
                stat=os.fstat(f.fileno())
                signature=(row["sha"],str(path),stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)
                with guard:
                    if cache.get(key)!=signature:
                        h=hashlib.sha256()
                        for block in iter(lambda:f.read(4<<20),b""):
                            h.update(block)
                        if h.hexdigest()!=row["sha"]:
                            raise ValueError("source verification failed")
                        cache[key]=signature
                size=stat.st_size
                start,end=0,size-1
                header=self.headers.get("Range")
                if header:
                    match=re.fullmatch(r"bytes=(\d*)-(\d*)",header)
                    if not match or not any(match.groups()):
                        return self.send_error(416)
                    a,b=match.groups()
                    if a:
                        start=int(a)
                        if b:
                            end=min(end,int(b))
                    else:
                        start=max(0,size-int(b))
                    if start>end:
                        return self.send_error(416)
                self.send_response(206 if header else 200)
                self.send_header("Content-Type",mimetypes.guess_type(str(path))[0] or "application/octet-stream")
                self.send_header("Accept-Ranges","bytes")
                if header:
                    self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length",str(end-start+1))
                self.end_headers()
                f.seek(start)
                remaining=end-start+1
                while remaining:
                    data=f.read(min(remaining,256<<10))
                    if not data:
                        return
                    self.wfile.write(data)
                    remaining-=len(data)

    with ThreadingHTTPServer(("127.0.0.1",int(port)),Handler) as server:
        print(json.dumps({"url":f"http://127.0.0.1:{server.server_port}/"}),flush=True)
        server.serve_forever()
