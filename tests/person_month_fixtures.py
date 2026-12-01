"""Two constructed June 1994 review cases using a silent 2009 White House archival insert.

The dates and Flite narration are synthetic fixture evidence. Supply the public-domain
March 14, 2009 weekly address cited in QUALIFICATION.md. The name-only control uses no
archival pixels or voice. No source recording is being dated historically by this test.
"""
import json
from pathlib import Path
import subprocess
import sys

from filming_date_fixture import generate


def prepare(exe, archive, directory, base_library=None):
    directory.mkdir()
    library = directory / "library"
    if base_library:
        subprocess.run([exe,"backup",base_library,library],check=True,stdout=subprocess.DEVNULL)
    def call(action, *args):
        return json.loads(subprocess.check_output([exe,action,library,*args]))

    base = directory / "Date slate.mp4"
    generate(base)
    visible = directory / "Archival appearance.mp4"
    subprocess.run(["ffmpeg","-nostdin","-v","error","-n","-i",base,"-ss","32","-i",archive,
                    "-filter_complex","[1:v]scale=480:-2,setpts=PTS-STARTPTS+4.8/TB[insert];"
                    "[0:v][insert]overlay=(W-w)/2:(H-h)/2:enable='between(t,4.8,8.0)'[v]",
                    "-map","[v]","-map","0:a","-t","14","-c:v","libx264","-pix_fmt","yuv420p","-c:a","copy",visible],
                   check=True)
    mention = directory / "Spoken mention.mp4"
    generate(mention,narration="Today is June twelfth nineteen ninety four. The book mentions Barack Obama.")
    for path in (visible,mention):
        key=call("ingest",path)["id"]
        call("promote",key)
        rows=call("filming-dates",key)["candidates"]
        spoken=next(r for r in rows if r["kind"]=="speech" and "1994-06-12" in r["dates"])
        overlay=next(r for r in rows if r["kind"]=="ocr" and "1994-06-18" in r["dates"])
        call("review-month",key,spoken["id"],"1994-06-12",overlay["id"],"1994-06-18")
        print(path.name,spoken["text"],overlay["text"],flush=True)
    call("save-month-view","June 1994")


if __name__=="__main__":
    prepare(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),*sys.argv[4:])
