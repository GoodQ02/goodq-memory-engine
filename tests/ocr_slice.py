"""Run the real CLI against an operator-owned video with an opening blank frame."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def run(*args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE).stdout


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pixels(path, index):
    # Independent oracle: sequentially decode by display ordinal, never by app PTS.
    return run("ffmpeg", "-nostdin", "-v", "error", "-noautorotate", "-i", path,
               "-map", "0:v:0", "-vf", f"select=eq(n\\,{index})", "-frames:v", "1",
               "-pix_fmt", "rgb24", "-f", "rawvideo", "-")


def check(args):
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    lib = out / "library.sqlite"
    assert digest(args.source.read_bytes()) == args.source_sha
    imported = json.loads(run(args.cli, "import", lib, args.source, "0", str(args.at_ms)))
    assert len(imported) == 2
    blank = pixels(args.source, 0)
    expected = pixels(args.source, args.ordinal)
    assert blank and max(blank) <= 8 and len(expected) == len(blank) and expected != blank
    passes = []
    for name in ("initial", "reopened"):
        # Each invocation exits, closing all handles. Neither read needs a model.
        frames = json.loads(run(args.cli, "frames", lib))
        assert len(frames) == 2
        first, target = frames
        assert first["pts"] == 0 and first["region_count"] == 0
        assert target["pts"] == args.pts and target["stream"] == args.stream
        assert target["time_base"] == args.time_base and target["source_sha256"] == args.source_sha
        assert target["region_count"] > 0
        hits = json.loads(run(args.cli, "search", lib, args.word))
        assert len(hits) == 1, hits
        hit, = hits
        assert hit["frame_id"] == target["id"] and hit["text"].casefold() == args.word.casefold()
        x0, y0, x1, y1 = hit["bbox"]
        assert 0 <= x0 < x1 <= target["width"] and 0 <= y0 < y1 <= target["height"]
        assert json.loads(run(args.cli, "search", lib, args.negative)) == []
        for frame, oracle, suffix in ((first, blank, "blank"), (target, expected, "hit")):
            path = out / f"{name}-{suffix}.png"
            run(args.cli, "open", lib, str(frame["id"]), path)
            assert pixels(path, 0) == oracle
        passes.append({"frames": frames, "hit": hit, "false_hits": 0})
    assert passes[0] == passes[1]
    print(json.dumps({"source_sha256": args.source_sha, "frame_rgb_sha256": digest(expected),
                      "blank_rgb_sha256": digest(blank), "passes": passes}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "output", "cli"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("at-ms", "ordinal", "pts", "stream"):
        parser.add_argument("--" + name, type=int, required=True)
    for name in ("word", "negative", "source-sha", "time-base"):
        parser.add_argument("--" + name, required=True)
    check(parser.parse_args())
