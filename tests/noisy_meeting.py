"""Make a 5 dB SNR control from a mono 16-bit AMI clip and score the manual words."""
from array import array
import argparse
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import wave

from subtitle_comparison import edits, tokens


def mix(source, destination):
    if destination.exists():
        raise FileExistsError(destination)
    with wave.open(str(source),"rb") as f:
        if (f.getframerate(),f.getsampwidth(),f.getnchannels()) != (16000,2,1):
            raise ValueError("expected 16 kHz mono PCM")
        samples = array("h", f.readframes(f.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    rng = random.Random(271828)
    noise = [rng.gauss(0,1) for _ in samples]
    scale = math.sqrt(sum(s*s for s in samples)/sum(n*n for n in noise)) / 10**(5/20)
    values = [s+n*scale for s,n in zip(samples,noise)]
    gain = min(1,32760/max(map(abs,values)))
    output = array("h",(round(v*gain) for v in values))
    if sys.byteorder != "little":
        output.byteswap()
    with wave.open(str(destination),"wb") as f:
        f.setparams((1,2,16000,len(output),"NONE","not compressed"))
        f.writeframes(output.tobytes())


def score(cli,library,key,reference):
    rows=json.loads(subprocess.check_output([cli,"timeline",library,key]))
    original=json.loads(reference.read_text(encoding="utf-8"))
    ref=tokens(" ".join(r["words"] for r in sorted(original,key=lambda r:r["start_time"])))
    hyp=tokens(" ".join(r["text"] for r in rows if r["kind"]=="speech"))
    distance=edits(ref,hyp)
    return {"reference_words":len(ref),"recognized_words":len(hyp),"sequence_edits":distance,
            "reference_relative_edit_rate":distance/len(ref)}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="action",required=True)
    prepare=commands.add_parser("mix")
    for name in ("source","destination"):
        prepare.add_argument(name,type=Path)
    compare=commands.add_parser("score")
    for name in ("cli","library","key","reference"):
        compare.add_argument(name,type=Path if name!="key" else str)
    args=parser.parse_args()
    if args.action=="mix":
        mix(args.source,args.destination)
    else:
        print(json.dumps(score(args.cli,args.library,args.key,args.reference),indent=2))
