"""Verify anonymous AMI turns against the independent RTTM, then reopen and play both.

Run with EXE LIBRARY AMI_RTTM after promoting the matched-context EN2002d excerpt.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from ami_comparison import compare
from sightings_reader import reader


def check(exe, library, rttm):
    def cli(action, *args):
        return json.loads(subprocess.check_output([exe, action, library, *args]))

    source_sha = "3799465f48f0cf14c9ec4cedd085b3f36d4893a1f48748c37e4eb4a893d617de"
    matches = [r for r in cli("recordings") if r["sha"] == source_sha]
    assert len(matches) == 1
    recording = matches[0]["id"]
    turns = json.loads((library / "jobs" / recording / "speakers.json").read_bytes())["segments"]
    truth = rttm.read_text()
    metrics = compare(truth, turns, details=True)
    assert metrics["detected_speakers"] == 4 and metrics["diarization_error_rate"] < .2513
    target = next(s for s, name in metrics["mapping"].items() if name == "FEO072")
    other = next(s for s, name in metrics["mapping"].items() if name == "FEO070")
    references = [line.split() for line in truth.splitlines() if line.split()[7] == "FEO072"]
    assert len(references) == 2
    timeline = cli("timeline", recording)
    playback = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--autoplay-policy=no-user-gesture-required"])
        for mode in ("serve", "serve-review"):
            with reader(exe, library, mode) as origin:
                origin = origin.rstrip("/")
                with urlopen(origin + "/source?id=" + recording) as stream:
                    assert hashlib.sha256(stream.read()).hexdigest() == source_sha
                page = browser.new_page()
                page.goto(origin)
                with page.expect_response(lambda res: "/timeline?id=" + recording in res.url):
                    page.select_option("#record", recording)
                expect(page.locator("#hits button")).to_have_count(len(timeline))
                observed = set()
                for ref in references:
                    start, duration = map(float, ref[3:5])
                    end = start + duration
                    row = next(t for t in timeline if t["kind"] == "speaker_turn"
                               and t["text"] == f"Speaker {target}" and t["start"] <= start and t["end"] >= end)
                    observed.add(row["id"])
                    page.locator("#hits button").nth(timeline.index(row)).click()
                    page.wait_for_function("""([id, t]) => {
                        const v = document.querySelector('video');
                        return v.currentSrc.endsWith('/source?id='+id) && v.readyState >= 2 &&
                               !v.seeking && Math.abs(v.currentTime-t) < .15;
                    }""", arg=[recording, row["start"]])
                    video = page.locator("video")
                    before = video.evaluate("v => [v.currentTime, v.webkitAudioDecodedByteCount]")
                    video.evaluate("v => v.play()")
                    page.wait_for_function("""([end, bytes]) => {
                        const v = document.querySelector('video');
                        return v.currentTime >= end && v.webkitAudioDecodedByteCount > bytes;
                    }""", arg=[end, before[1]])
                    after = video.evaluate("v => {v.pause(); return [v.currentTime, v.webkitAudioDecodedByteCount]}")
                    concurrent = sum(max(0, min(end,t["end"])-max(start,t["start"])) for t in turns if t["speaker"] == other)
                    playback.append(dict(mode=mode, reference=[start,end], evidence=row["id"], label=row["text"],
                                         before=before, after=after, other_speaker_seconds=concurrent))
                assert len(observed) == 2
                page.close()
        browser.close()
    return {"comparison": metrics, "playback": playback}


if __name__ == "__main__":
    print(json.dumps(check(*map(Path, sys.argv[1:])), indent=2))
