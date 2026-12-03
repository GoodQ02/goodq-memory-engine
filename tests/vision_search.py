"""Exercise a reopened, promoted two-month public fixture through the packaged CLI."""
import argparse
import json
import math
from pathlib import Path
import subprocess


def verify(cli, library):
    def call(action, query):
        return json.loads(subprocess.check_output([cli, action, library, query]))

    frame = call("similar", "a man in a suit speaking in the White House")[0]
    # Change-triggered sampling adds several valid source frames inside this insert.
    timeline = call("timeline", frame["recording"])
    faces = {r["start"] for r in timeline if r["kind"] == "face"}
    assert frame["kind"] == "frame" and 4.8 <= frame["start"] <= 8.0 and frame["start"] in faces, frame
    caption = call("semantic", "president obama on the white house")[0]
    assert caption["kind"] == "caption" and 4.8 <= caption["start"] <= 8.0 and caption["start"] in faces, caption
    assert caption["text"] == "president obama on the white house" and caption["score"] > 0.99
    assert any(r["kind"] == "caption" and r["start"] == 5.0 and r["text"] == caption["text"] for r in timeline)

    sounds = call("sounds", "someone speaking")
    windows = sorted((hit["start"], hit["end"]) for hit in sounds)
    assert windows == [(0.0, 10.0), (10.0, 20.0), (20.0, 28.032)], windows
    assert all(hit["kind"] == "sound" and math.isfinite(hit["score"]) for hit in sounds)
    return {"frame_seconds": frame["start"], "caption": caption["text"],
            "sound_seconds_by_rank": [hit["start"] for hit in sounds]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.cli.resolve(), args.library.resolve()), indent=2))
