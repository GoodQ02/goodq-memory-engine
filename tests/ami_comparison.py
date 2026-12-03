"""Compare anonymous turns with AMI RTTM on the exact annotated time axis."""
import argparse
from itertools import permutations
import json
from pathlib import Path


def compare(rttm, turns, *, details=False, window=None):
    if window is not None and not 0 <= window[0] < window[1] <= 60:
        raise ValueError("overlap window must be inside the 60-second AMI excerpt")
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
    window_spans = []
    false_overlap = 0.0
    for a, b in zip(edges, edges[1:]):
        midpoint = (a+b)/2
        r = {s for x,y,s in reference if x <= midpoint < y}
        h = {s for x,y,s in hypothesis if x <= midpoint < y}
        dt = b-a
        total += dt*len(r)
        miss += dt*max(0,len(r)-len(h))
        alarm += dt*max(0,len(h)-len(r))
        paired += dt*min(len(r),len(h))
        if window is not None:
            if len(r) < 2 and len(h) >= 2:
                false_overlap += dt
            covered = min(b, window[1]) - max(a, window[0])
            if covered > 0 and len(r) >= 2:
                window_spans.append((covered, r, h))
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
    if window is not None:
        mapping = dict(zip(speakers, assignment))
        both = exact = 0.0
        for duration, expected, detected in window_spans:
            actual = {mapping[s] for s in detected}
            if expected <= actual:
                both += duration
                if expected == actual:
                    exact += duration
        metrics["overlap_window"] = {
            "start": window[0], "end": window[1],
            "reference_overlap_seconds": sum(row[0] for row in window_spans),
            "all_reference_speakers_seconds": both, "exact_speaker_set_seconds": exact,
            "whole_clip_false_overlap_seconds": false_overlap,
        }
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rttm", type=Path)
    parser.add_argument("speakers", type=Path)
    parser.add_argument("--overlap", type=float, nargs=2, metavar=("START", "END"),
                        help="score simultaneous speakers using the whole-clip mapping")
    args = parser.parse_args()
    print(json.dumps(compare(args.rttm.read_text(), json.loads(args.speakers.read_bytes())["segments"],
                             window=args.overlap), indent=2))
