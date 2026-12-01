"""Qualify the configured speech worker through fresh ingestion and reopened search.

Arguments are EXE, frozen media directory, reference directory and new output directory.
Use the AMI and Tears of Steel public fixtures described in QUALIFICATION.md.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from tempfile import TemporaryDirectory

from speech_music import generate
from subtitle_comparison import edits, score, tokens


def confirm_film_repeat(exe, movie, output, film_id):
    """Decode the same audio in a fresh worker and compare the promoted word timeline."""
    def transcript(library, key):
        timeline = json.loads(subprocess.check_output([exe,"timeline",library,key]))
        return [(r["original"],r["start"],r["end"],r["detail"]["support"],
                 [(w["word"],w["start"],w["end"]) for w in r["detail"]["words"]])
                for r in timeline if r["kind"]=="speech"]

    original = transcript(output/"library",film_id)
    assert original
    ffmpeg = exe.resolve().parent/"ffmpeg"/"bin"/"ffmpeg.exe"
    with TemporaryDirectory(dir=output) as tmp:
        wav = Path(tmp)/"film.wav"
        subprocess.run([ffmpeg if ffmpeg.exists() else "ffmpeg","-nostdin","-v","error","-i",movie,
                        "-map","0:a:0","-af","aresample=16000:async=1","-ac","1","-c:a","pcm_s16le",wav],check=True)
        library = Path(tmp)/"library"
        job = json.loads(subprocess.check_output([exe,"ingest",library,wav],
                         env=dict(os.environ,GOODQ_PROFILE="core")))
        subprocess.run([exe,"promote",library,job["id"]],check=True,stdout=subprocess.DEVNULL)
        repeated = transcript(library,job["id"])
    assert original==repeated, "Fresh film decoding changed transcript, support or word times"
    receipt = {"segments":len(original),"timed_words":sum(len(s[-1]) for s in original),
               "transcript_sha256":hashlib.sha256(json.dumps(original).encode()).hexdigest()}
    (output/"repeat.json").write_text(json.dumps(receipt,indent=2))


def qualify(exe, fixtures, references, output):
    output.mkdir()
    library = output / "library"
    generate(output)
    frozen = {
        "ami-ami_en2002d_2132.mkv":"3799465f48f0cf14c9ec4cedd085b3f36d4893a1f48748c37e4eb4a893d617de",
        "ami-plus-noise.mkv":"bfb44b943954ef1c6313213f41332e2647731734560fdcf8cd73647401d171f3",
        "tears-public.mp4":"511bd12cd4dd14b4fd3c645db7e4c05afa9db335f4f63af3f351e84c803c943f"}
    srt = references / "TOS-en.srt"
    manual = references / "ami-ami_en2002d_2132.json"
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest(manual)=="8a77aab95e65e301f3cb23cfd0a0641b3295a9da5686ff30f2ab12d0f282e229"
    assert digest(srt)=="ce9578f6fe098a5821045a38884b229160f9e7ba27890448a92f5be330c6e6fe"
    words=tokens(" ".join(r["words"] for r in sorted(json.loads(manual.read_bytes()),key=lambda r:r["start_time"])))
    assert len(words)==153
    def call(action,*args):
        return json.loads(subprocess.check_output([exe,action,library,*args]))
    results={}
    for path in [output/"instrumental.wav",output/"speech-over-music.wav",*(fixtures/name for name in frozen)]:
        if path.name in frozen:
            assert digest(path)==frozen[path.name]
        start=time.monotonic()
        job=call("ingest",path)
        call("promote",job["id"])
        rows=[r for r in call("timeline",job["id"]) if r["kind"]=="speech"]
        text=" ".join(r["original"] for r in rows)
        result={"id": job["id"], "sha": job["source_sha"],"policy":job["policy"],
                "wall_seconds":round(time.monotonic()-start,2),"speech_seconds":job["stages"]["speech"]["seconds"]}
        if path.stem.startswith("ami-"):
            result["edits"]=edits(words,tokens(text))
        elif path.suffix==".wav":
            result["words"]=tokens(text)
        else:
            timed=[dict(original=w["word"],start=w["start"]+r["detail"]["clock_offset"],
                        end=w["end"]+r["detail"]["clock_offset"]) for r in rows for w in r["detail"]["words"]]
            result["subtitles"]=score(srt,timed)
        results[path.stem]=result
        (output/"scores.json").write_text(json.dumps(results,indent=2))
    noisy=results["ami-plus-noise"]
    hits=call("find","plain text file")
    noisy["phrase_hits"]=[{"start":h["start"],"end":h["end"]} for h in hits[:5]
                          if h["recording"]==noisy["id"] and h["kind"]=="speech" and h["start"]<=4 and h["end"]>=0]
    (output/"scores.json").write_text(json.dumps(results,indent=2))
    assert results["instrumental"]["words"]==[]
    assert results["speech-over-music"]["words"]==tokens("The silver bicycle is beside the garden gate")
    assert results["ami-ami_en2002d_2132"]["edits"]<=37 and noisy["edits"]<=81 and noisy["phrase_hits"]
    assert results["tears-public"]["subtitles"]["reference_word_occurrences_present_within_1s"]>=263
    confirm_film_repeat(exe,fixtures/"tears-public.mp4",output,results["tears-public"]["id"])


if __name__=="__main__":
    qualify(*(Path(v) for v in sys.argv[1:]))
