"""Ingest an eight-frame public title, then open the exact searchable frame in a fresh reader."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from playwright.sync_api import sync_playwright
from ocr_slice import pixels, run
from sightings_reader import open_fixture_moment, reader


def fixture(path):
    run("ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
        "color=c=0x292d32:s=640x360:r=25:d=10", "-f", "lavfi", "-i",
        "anullsrc=r=16000:cl=mono", "-vf",
        "drawtext=text=COPPER LANTERN:fontsize=38:fontcolor=white:x=(w-tw)/2:y=(h-th)/2:"
        "enable='gte(t,2.32)*lt(t,2.64)'", "-t", "10", "-c:v", "libx264", "-c:a", "aac", path)


def check(exe, source, library, ingest):
    def call(command, *args):
        return json.loads(run(exe, command, library, *map(str, args)))

    if ingest:
        job = call("ingest", source)
        call("promote", job["id"])
    recording, = [r["id"] for r in call("recordings") if Path(r["path"]).samefile(source)]
    # Decode every source frame independently of the sampler and the OCR engine.
    size = 160 * 90
    gray = run("ffmpeg", "-nostdin", "-v", "error", "-i", source, "-vf", "scale=160:90",
               "-pix_fmt", "gray", "-f", "rawvideo", "-")
    assert len(gray) == 250 * size
    visible = {n for n in range(250) if max(gray[n*size:(n+1)*size]) > 160}
    assert visible == set(range(58, 66))
    hits = [r for r in call("find", "COPPER LANTERN") if r["recording"] == recording and r["kind"] == "ocr"]
    assert hits, "automatic ingest missed the eight-frame title"
    assert all(r["text"].casefold() == "copper lantern" and round(r["start"] * 25) in visible for r in hits)
    frames = json.loads(run(exe, "frames", library / "jobs" / recording / "ocr.sqlite"))
    blank = [f for f in frames if f["pts"] * Fraction(f["time_base"]) * 25 not in visible]
    assert blank and all(f["region_count"] == 0 for f in blank)
    assert any(f["pts"] == 0 for f in blank) and any(f["pts"] * Fraction(f["time_base"]) >= 2.64 for f in blank)
    assert not call("find", "quantum marmalade")

    with sync_playwright() as pw, TemporaryDirectory() as temp:
        browser = pw.chromium.launch(channel="chrome")
        with reader(exe, library, "serve") as url:
            page = browser.new_page()
            page.goto(url)
            page.locator("#query").fill("COPPER LANTERN")
            page.locator("#query").press("Enter")
            button = page.locator("#hits button").filter(has_text="ocr").first
            hit = hits[0]
            landing = open_fixture_moment(page, button, hit)
            assert round(landing * 25) in visible
            exact = Path(temp) / "selected.png"
            with urlopen(page.locator("#frame").evaluate("img => img.src")) as response:
                exact.write_bytes(response.read())
            assert pixels(exact, 0) == pixels(source, round(hit["start"] * 25))
        browser.close()
        # Explicit import is an independent negative control. None of these frames
        # are supplied to the automatic ingest or to its search reader.
        blanks = sorted(set(range(250)) - visible)
        controls = Path(temp) / "blanks.sqlite"
        run(exe, "import", controls, source, *(str(n * 40) for n in blanks))
        controls_frames = json.loads(run(exe, "frames", controls))
        assert [f["pts"] * Fraction(f["time_base"]) * 25 for f in controls_frames] == blanks
        assert all(f["region_count"] == 0 for f in controls_frames)
        assert json.loads(run(exe, "search", controls, "COPPER LANTERN")) == []
    return {"recording": recording, "ocr_times": [r["start"] for r in hits], "browser_time": landing,
            "blank_times": [float(f["pts"] * Fraction(f["time_base"])) for f in blank], "blank_regions": 0,
            "all_blank_frames_checked": len(blanks)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--reopen", type=Path, help="Use an already promoted fixture library")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        source = args.source or Path(temp) / "hold-overlay.mp4"
        if args.source is None:
            fixture(source)
        result = check(args.exe.resolve(), source.resolve(), args.reopen or Path(temp) / "library", not args.reopen)
        print(json.dumps(result, indent=2))
