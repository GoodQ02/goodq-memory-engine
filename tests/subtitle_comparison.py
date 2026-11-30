"""Compare promoted ASR with an external SRT witness. Subtitles may edit speech."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import unicodedata


def seconds(stamp):
    h,m,s = stamp.replace(",",".").split(":")
    return int(h)*3600+int(m)*60+float(s)


def tokens(line):
    return re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKC",line).lower().replace("'","").replace("’",""))


def edits(a,b):
    last = list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):
            row.append(min(row[-1]+1,last[j]+1,last[j-1]+(x!=y)))
        last=row
    return last[-1]


def score(srt,segments):
    text = srt.read_text(encoding="utf-8-sig",errors="replace")
    refs=[]
    for block in re.split(r"\n\s*\n",text.strip()):
        lines=block.splitlines()
        if len(lines)<3:
            continue
        a,b=lines[1].split(" --> ")
        words=tokens(" ".join(lines[2:]))
        if words:
            refs.append((seconds(a),seconds(b),words))
    if not refs:
        raise ValueError("empty subtitle reference")
    recognized=[w for s in segments for w in tokens(s["original"])]
    reference=[w for _,_,words in refs for w in words]
    matched=0
    for start,end,words in refs:
        near=[w for s in segments if s["end"]>=start-1 and s["start"]<=end+1 for w in tokens(s["original"])]
        matched+=sum((Counter(words)&Counter(near)).values())
    return {"subtitle_cues":len(refs),"subtitle_words":len(reference),"recognized_words":len(recognized),
            "asr_segments":len(segments),"sequence_edits":edits(reference,recognized),
            "reference_word_occurrences_present_within_1s":matched,
            "timed_reference_word_coverage":matched/len(reference),
            "subtitle_relative_edit_rate":edits(reference,recognized)/len(reference)}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("cli","root","id","srt"):
        p.add_argument(name)
    a=p.parse_args()
    timeline=json.loads(subprocess.check_output([a.cli,"timeline",a.root,a.id]))
    print(json.dumps(score(Path(a.srt),[s for s in timeline if s["kind"]=="speech"]),indent=2))
