"""Compare anonymous turns with AMI RTTM on the exact annotated time axis."""
from itertools import permutations
import json
from pathlib import Path
import sys


def compare(rttm, turns, *, details=False):
    reference = []
    for line in rttm.splitlines():
        _, _, _, start, duration, _, _, speaker, *_ = line.split()
        reference.append((float(start), float(start) + float(duration), speaker))
    hypothesis = [(s["start"], s["end"], s["speaker"]) for s in turns]
    refs = sorted({s for _, _, s in reference})
    speakers = sorted({s for _, _, s in hypothesis})
    edges = sorted({0.0, 60.0, *(t for row in reference + hypothesis for t in row[:2] if 0 < t < 60)})
    miss = alarm = total = paired = 0
    overlap = {}
    for a, b in zip(edges, edges[1:]):
        midpoint = (a+b)/2
        r = {s for x,y,s in reference if x <= midpoint < y}
        h = {s for x,y,s in hypothesis if x <= midpoint < y}
        dt = b-a
        total += dt*len(r)
        miss += dt*max(0,len(r)-len(h))
        alarm += dt*max(0,len(h)-len(r))
        paired += dt*min(len(r),len(h))
        for i in r:
            for j in h:
                overlap[i,j] = overlap.get((i,j),0) + dt
    labels = refs + [None]*max(0,len(speakers)-len(refs))
    def agreement(assignment):
        return sum(overlap.get(pair,0) for pair in zip(assignment,speakers))
    assignment = max(permutations(labels,len(speakers)), key=agreement)
    best = agreement(assignment)
    confusion = max(0,paired-best)
    metrics = {"reference_speakers":len(refs),"detected_speakers":len(speakers),
            "reference_speaker_seconds":total,"miss_seconds":miss,"false_alarm_seconds":alarm,
            "confusion_seconds":confusion,"diarization_error_rate":(miss+alarm+confusion)/total}
    if details:
        metrics["mapping"] = dict(zip(speakers, assignment))
    return metrics


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1]).read_text(),
                             json.loads(Path(sys.argv[2]).read_text())["segments"]),indent=2))
