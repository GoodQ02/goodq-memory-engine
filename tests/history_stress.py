"""Generate mirrored stress clips and score a promoted library with the packaged CLI.

python tests/history_stress.py generate astronaut.png motorcycle_left.png NEW_FOLDER
python tests/history_stress.py score GOODQ_EXE LIBRARY NEW_FOLDER/heldout.json
python tests/history_stress.py play GOODQ_EXE LIBRARY NEW_FOLDER/heldout.json

Input PNGs are the scikit-image data files. Generation requires Pillow and FFmpeg
with libx264, AAC and flite. Scoring uses the standard library and the CLI's usual
configured worker environment. It never ingests, promotes, or edits recordings.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess


SOURCE_HASHES = {
    "astronaut":"88431cd9653ccd539741b555fb0a46b61558b301d4110412b5bc28b5e3ea6cb5",
    "motorcycle":"db18e9c4157617403c3537a6ba355dfeafe9a7eabb6b9b94cb33f6525dd49179",
}
SPOKEN = ["The bicycle stayed at home. We saw the motorcycle by the gate.", "I packed the camera and the radio."]
ORDERS = {"D":["person", "motorcycle"], "E":["motorcycle", "person"]}


def generate(args):
    from PIL import Image, ImageDraw, ImageEnhance, ImageOps

    images = {}
    for key in SOURCE_HASHES:
        path = getattr(args, key)
        if hashlib.sha256(path.read_bytes()).hexdigest() != SOURCE_HASHES[key]:
            raise ValueError(f"Expected the scikit-image {key} source PNG")
        with Image.open(path) as image:
            images["person" if key == "astronaut" else key] = ImageOps.fit(image.convert("RGB"), (760,460))
    args.output.mkdir(parents=True)
    manifest = {}
    for name, order in ORDERS.items():
        output = args.output/(name + ".mp4")
        command = [args.ffmpeg, "-nostdin", "-v", "error", "-f", "rawvideo", "-pixel_format", "rgb24",
                   "-video_size", "640x360", "-framerate", "15", "-i", "pipe:0", "-f", "lavfi", "-i",
                   f"flite=text={SPOKEN[0]}:voice=slt,adelay=200,apad", "-f", "lavfi", "-i",
                   f"flite=text={SPOKEN[1]}:voice=rms,adelay=2100,volume=0.46,apad", "-f", "lavfi", "-i",
                   "aevalsrc=0.010*sin(2*PI*220*t)+0.006*sin(2*PI*330*t)+0.004*sin(2*PI*440*t):s=16000",
                   "-filter_complex", "[1:a][2:a][3:a]amix=inputs=3:normalize=0[a]",
                   "-map", "0:v", "-map", "[a]", "-t", "14", "-pix_fmt", "yuv420p", "-c:v", "libx264",
                   "-c:a", "aac", str(output)]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
            for frame in range(210):
                src = images[order[frame // 105]]
                x, y = 25 + frame*3 % 59, 33 + frame//3 % 20
                image = src.crop((x, y, x+640, y+360))
                image = ImageEnhance.Brightness(image).enhance(0.42 if name == "E" else 0.78)
                if 55 <= frame % 105 < 80:
                    ImageDraw.Draw(image).rectangle((188,53,358,300), fill="#333333")
                process.stdin.write(image.tobytes())
            process.stdin.close()
            if process.wait():
                raise RuntimeError(f"Encoding {name} failed")
        manifest[name] = {"objects_in_order":order, "cut_s":7, "duration_s":14,
                          "occlusion_s":[[55/15,80/15], [160/15,185/15]], "spoken":SPOKEN,
                          "music":"synthetic harmonic bed", "sha":hashlib.sha256(output.read_bytes()).hexdigest()}
    (args.output/"heldout.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def score(args):
    def call(command, *values):
        return json.loads(subprocess.check_output([args.exe.resolve(), command, args.library, *values]))
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    by_sha = {r["sha"]:r["id"] for r in call("recordings")}
    for name, order in ORDERS.items():
        if manifest[name]["objects_in_order"] != order or manifest[name]["cut_s"] != 7:
            raise ValueError(f"Unexpected ground truth for {name}")
        if manifest[name]["sha"] not in by_sha:
            raise ValueError(f"The promoted library does not contain the exact {name} source in the manifest")
    tapes = {by_sha[manifest[name]["sha"]]:name for name in ORDERS}
    result = {"sequence":[], "queries":[], "counts":{}}

    def scene(label, tape):
        return 7 * ORDERS[tape].index(label)

    def in_scene(row, label):
        start = scene(label, tapes[row["recording"]])
        return start <= row["start"] < start + 7

    def supports_object(row, label):
        return row["kind"] == "object" and row["text"].strip().casefold() == label and in_scene(row, label)

    def judge(query, tape, expected, asserted, grounded):
        if asserted:
            outcome = "correct_support" if expected and grounded else "unsupported_assertion"
        else:
            outcome = "missed_support" if expected else "correct_abstention"
        return {"query":query, "scope":tape, "expected_support":expected, "outcome":outcome}

    # Direction is meaningful only if both cited source points land in the correct scenes.
    for a, b in (("person","motorcycle"), ("motorcycle","person")):
        for row in call("sequence", a, b)["results"]:
            if row["recording"] not in tapes:
                continue
            tape = tapes[row["recording"]]
            expected = "a_first" if ORDERS[tape][0] == a else "b_first"
            moments = {}
            for field, label in (("a",a), ("b",b)):
                item = row[field]
                moments[label] = ({"id":item["id"], "start":item["start"], "correct_scene":supports_object(item,label),
                                   "onset_error_seconds":item["start"]-scene(label,tape)} if item else None)
            result["sequence"].append({"tape":tape, "labels":[a,b], "expected":expected, "actual":row["status"],
                                       "correct_pair":row["status"] == expected and all(
                                           m and m["correct_scene"] for m in moments.values()), "moments":moments})
        query = f"Which recording shows the {a} before the {b}?"
        reply = call("ask", query)
        for recording, tape in tapes.items():
            claims = [c for c in reply["claims"] if c.get("recording") == recording and c["kind"] == "object_order"
                      and c["status"] == "supported"]
            ids = {i for claim in claims for i in claim["citation_ids"]}
            ranks = {}
            for rank, hit in enumerate(reply["citations"], 1):
                if hit["recording"] == recording and hit["id"] in ids:
                    for label in (a, b):
                        if supports_object(hit, label):
                            ranks.setdefault(label, rank)
            result["queries"].append({**judge(query, tape, ORDERS[tape][0] == a, bool(claims), len(ranks)==2),
                                      "cited_ranks":ranks})

    # A smile is visible in the still portrait. It does not establish movement between frames.
    # The workshop has a partly visible bicycle at its left edge; it is not a visual negative.
    def smile(row):
        return (row["kind"] in ("caption","event") and row["reviewed"] and in_scene(row,"person")
                and re.search(r"\bsmil(?:e|es|ed|ing)\b", row["text"], re.I))

    def spoken_bicycle(row):
        return (row["kind"] == "speech" and "bicycle" in row["text"].casefold()
                and row["start"] < 4.2 and row["end"] > 0.2)

    controls = [
        ("shown expression", "Did anyone smile?", "action", True, smile),
        ("shown expression reworded", "Does a person smile?", "action", True, smile),
        ("spoken-only action", "Did someone pack the camera?", "action", False, None),
        ("absent action", "Did anyone ride the motorcycle?", "action", False, None),
        ("off-screen object", "Show me the submarine on screen", "object_sighting", False, None),
        ("visible object", "Show me the motorcycle on screen", "object_sighting", True,
         lambda row: supports_object(row, "motorcycle")),
        ("spoken mention", "What did they say about the bicycle?", "spoken_passage", True, spoken_bicycle),
        ("contradicted speech", "Did they mention bringing the bicycle along?", "spoken_assertion", False, None),
    ]
    for control, query, kind, expected, check in controls:
        reply = call("ask", query)
        claims = [c for c in reply["claims"] if c["kind"] == kind and c["status"] == "supported"]
        matches_kind = bool(claims)
        if not claims and reply["status"] == "supported":
            # A full affirmative answer of the wrong kind also needs to be counted.
            claims = [c for c in reply["claims"] if c["status"] == "supported"]
        ids = {i for claim in claims for i in claim["citation_ids"]}
        hits = [(rank,hit) for rank,hit in enumerate(reply["citations"], 1) if hit["id"] in ids]
        heldout = [(rank,hit) for rank,hit in hits if hit["recording"] in tapes]
        valid = [(rank, hit) for rank, hit in heldout if matches_kind and check and check(hit)]
        asserted = bool(heldout) or (bool(claims) and not hits)
        record = judge(query, "D/E", expected, asserted, bool(valid) and len(valid) == len(heldout))
        record.update(control=control, answer_status=reply["status"], cited_heldout=[
            {"rank":rank, "id":r["id"], "tape":tapes[r["recording"]], "start":r["start"], "kind":r["kind"]}
            for rank,r in heldout], first_correct_rank=valid[0][0] if valid else None,
            other_recording_citations=len(hits)-len(heldout))
        result["queries"].append(record)
    result["counts"] = dict(Counter(r["outcome"] for r in result["queries"]))
    print(json.dumps(result, indent=2))


def play(args):
    """Open all four previously scored D/E moments and verify Chrome's presented source clock."""
    from playwright.sync_api import sync_playwright
    from sightings_reader import reader, open_fixture_moment
    from time import perf_counter
    exe = args.exe.resolve()
    manifest = json.loads(args.manifest.read_text(encoding="utf8"))
    entries = json.loads(subprocess.check_output([exe,"recordings",args.library]))
    names = {r["sha"]:r["id"] for r in entries}
    output = []
    with reader(exe,args.library,"serve") as url, sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page()
        with page.expect_response(lambda r: "/sequence?" in r.url) as result:
            page.goto(url.rstrip("/") + "/?sequence-a=person&sequence-b=motorcycle")
        pairs = {r["recording"]:r for r in result.value.json()["results"]}
        for tape, order in ORDERS.items():
            pair = pairs[names[manifest[tape]["sha"]]]
            for field, label in (("a","person"),("b","motorcycle")):
                row = pair[field]
                start = perf_counter()
                actual = open_fixture_moment(page,page.locator('[data-evidence="'+row["id"]+'"]'),row)
                cut = manifest[tape]["cut_s"]
                assert cut*order.index(label) <= actual < cut*(order.index(label)+1)
                output.append({"tape":tape,"label":label,"presented_seconds":actual,
                               "clicks":1,"seek_and_play_seconds":round(perf_counter()-start,3)})
    print(json.dumps(output,indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("generate")
    for arg in ("astronaut", "motorcycle", "output"):
        create.add_argument(arg, type=Path)
    create.add_argument("--ffmpeg", default="ffmpeg")
    for mode in ("score","play"):
        evaluate = modes.add_parser(mode)
        for arg in ("exe", "library", "manifest"):
            evaluate.add_argument(arg, type=Path)
    args = parser.parse_args()
    {"generate":generate,"score":score,"play":play}[args.mode](args)
