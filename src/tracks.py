"""Conservative associations between detections on adjacent sampled frames."""
from bisect import bisect_right
from contextlib import closing
from fractions import Fraction
import sqlite3

from staging import load


def iou(a,b):
    x1,y1 = max(a[0],b[0]), max(a[1],b[1])
    x2,y2 = min(a[2],b[2]), min(a[3],b[3])
    common = max(0,x2-x1)*max(0,y2-y1)
    union = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1])-common
    return common/union if union>0 else 0


def associate(frames):
    groups = []
    previous = []
    prior_scene = None
    for frame,scene,items in frames:
        candidates = []
        if scene == prior_scene:
            for ix,(label,box,group) in enumerate(previous):
                for j,(item_id,other,region) in enumerate(items):
                    if other == label:
                        score = iou(box,region)
                        if score >= 0.4:
                            candidates.append((-score,ix,j,group))
        used, linked = set(), {}
        for _,ix,j,group in sorted(candidates):
            if ix not in used and j not in linked:
                used.add(ix)
                linked[j] = group
        previous = []
        for j,(item,label,box) in enumerate(items):
            if j in linked:
                group = linked[j]
            else:
                group = len(groups)
                groups.append({"label":label, "members":[]})
            groups[group]["members"].append({"frame":frame,"object":item})
            previous.append((label,box,group))
        prior_scene = scene
    return [g for g in groups if len(g["members"]) >= 2]


def build(folder):
    objects = {}
    for i,item in enumerate(load(folder/"perception.json")["observations"]):
        if item["kind"]=="object":
            objects.setdefault(item["frame_id"],[]).append((i,item["text"],item["bbox"]))
    starts = [s["start"] for s in load(folder/"scenes.json")["intervals"]]
    origin = float(load(folder/"media.json")["format"].get("start_time",0))
    with closing(sqlite3.connect((folder/"ocr.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
        frames = [(f,bisect_right(starts,float(t*Fraction(clock))-origin)-1,objects.get(f,[]))
                  for f,t,clock in db.execute("SELECT id,pts,time_base FROM frames ORDER BY pts")]
    return {"method":"same class, adjacent samples in one shot, IoU >= 0.4","groups":associate(frames)}
