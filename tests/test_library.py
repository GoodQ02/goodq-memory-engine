"""Acceptance through the released commands, using an original generated movie."""
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def run(*command):
    return subprocess.run(command, check=True, stdout=subprocess.PIPE).stdout


def verify(cli, root, movie):
    def call(*args):
        return json.loads(run(cli, *args))
    broken=dict(os.environ,GOODQ_VISION_PYTHON=str(root/"missing-python"))
    failed=subprocess.run([cli,"ingest",root,movie],env=broken,capture_output=True)
    assert failed.returncode != 0
    state,=root.glob("jobs/*/job.json")
    interrupted=json.loads(state.read_text())
    assert interrupted["status"]=="failed" and interrupted["active"]=="vision"
    first_ocr=(state.parent/"ocr.sqlite").stat().st_mtime_ns
    job = call("ingest", root, movie)
    assert first_ocr==(state.parent/"ocr.sqlite").stat().st_mtime_ns
    assert job["status"] == "staged"
    assert call("find", root, "garden") == []
    call("promote", root, job["id"])
    speech = call("find", root, "garden")
    assert any(h["kind"] == "speech" and h["start"] < h["end"] for h in speech), speech
    assert any(h["kind"] == "ocr" for h in call("find", root, "ORBIT"))
    assert not call("find", root, "phantom invention")
    hit = speech[0]
    assert call("ingest", root, movie)["reused"] and call("find", root, "garden") == speech
    call("correct", root, hit["id"], "A reviewed silver bicycle.")
    assert call("find", root, "reviewed")[0]["reviewed"]
    assert not call("find", root, "garden")
    call("promote", root, job["id"])
    assert call("find", root, "reviewed")[0]["id"] == hit["id"]
    call("withdraw",root,job["id"])
    assert call("find",root,"reviewed")==[] and call("recordings",root)==[]
    call("promote",root,job["id"])
    call("reindex",root)
    assert call("find",root,"reviewed")[0]["id"]==hit["id"]
    event=call("event",root,"Garden sequence",hit["id"])
    assert call("find",root,"Garden sequence")[0]["detail"]["citations"]==[hit["id"]]
    assert event["reviewed"]
    assert call("export",root,job["id"])["recording"]["sha"]==job["source_sha"]
    scenes=[r for r in call("timeline",root,job["id"]) if r["kind"]=="scene"]
    assert scenes[0]["start"] == 0 and scenes[-1]["end"]==8
    assert all(a["end"]==b["start"] for a,b in zip(scenes,scenes[1:]))
    assert any(hit["id"] in s["observations"] for s in call("related",root,hit["id"])["scenes"])
    restored=root.parent/"restored library"
    assert call("backup",root,restored)["recordings"]==1
    assert call("find",restored,"reviewed")==call("find",root,"reviewed")
    assert call("timeline",restored,job["id"])==call("timeline",root,job["id"])
    wrong=subprocess.run([cli,"forget",restored,job["id"],"0"*64],capture_output=True)
    assert wrong.returncode and call("find",restored,"reviewed")
    assert call("forget",restored,job["id"],job["source_sha"])["removed"]==job["id"]
    assert not (restored/"jobs"/job["id"]).exists()
    assert call("find",restored,"reviewed")==[] and movie.exists()
    assert call("find",root,"reviewed")
    return job


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        movie = folder / "test.mp4"
        run("ffmpeg","-v","error","-f","lavfi","-i","color=black:s=480x240:r=10:d=8",
            "-f","lavfi","-i","flite=text=The silver bicycle is beside the garden gate:voice=slt",
            "-map","1:a","-map","0:v","-af","adelay=900,apad","-vf",
            "drawtext=text=ORBIT:fontsize=48:fontcolor=white:x=120:y=100:enable='gte(t,4)'",
            "-t","8","-c:a","aac","-c:v","libx264",movie)
        print(verify(Path(sys.argv[1]).resolve(), folder / "library", movie))
