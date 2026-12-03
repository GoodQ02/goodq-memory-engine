"""Check cross-recording voice suggestions against a frozen public fixture library.

Run with EXE LIBRARY PLAN_JSON. The plan maps each source filename to a public
reader_id. Each paired source must find its partner. Unpaired sources must abstain.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from sightings_reader import reader


def check(exe, library, plan):
    def cli(action, *args):
        return json.loads(subprocess.check_output([exe, action, library, *args]))

    fixtures = json.loads(plan.read_bytes())["records"]
    truth = {r["file"]: r["reader_id"] for r in fixtures}
    records = {Path(r["path"]).name: r["id"] for r in cli("recordings")}
    assert set(records) == set(truth)
    before = cli("people")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--autoplay-policy=no-user-gesture-required"])
        for mode in ("serve", "serve-review"):
            with reader(exe, library, mode) as origin:
                origin = origin.rstrip("/")
                page = browser.new_page()
                page.goto(origin)
                for fixture in fixtures:
                    with urlopen(origin + "/source?" + urlencode({"id":records[fixture["file"]]})) as media:
                        assert hashlib.sha256(media.read()).hexdigest() == fixture["sha256"]
                for name, speaker in truth.items():
                    key = records[name]
                    timeline = cli("timeline", key)
                    assert not any(r["kind"] in ("ocr", "caption") for r in timeline), name
                    assert any(r["kind"] == "frame" for r in timeline), name
                    assert all(0 <= r["start"] <= r["end"] <= 24 for r in timeline
                               if r["kind"] in ("voice", "speaker_turn")), name
                    voices = [r for r in timeline if r["kind"] == "voice"]
                    for voice in voices:
                        for start, end in voice["detail"].get("source_spans", [(voice["start"],voice["end"])]):
                            assert 0 <= start < end <= 24
                            assert not any(t["kind"] == "speaker_turn" and t["text"] != voice["text"]
                                           and t["start"] < end and t["end"] > start for t in timeline)
                    anchor = min(voices, key=lambda r: (r["start"] - r["end"], r["start"], r["id"]))
                    query = urlencode({"id": anchor["id"]})
                    with urlopen(origin + "/voice-suggestions?" + query) as response:
                        rows = json.load(response)
                    assert cli("voice-suggestions",anchor["id"]) == rows
                    expected = {records[n] for n in truth if n != name and truth[n] == speaker}
                    assert {r["recording"] for r in rows} == expected, (name, expected, rows)
                    assert len(rows) == len(expected)
                    assert all("vector" not in r["detail"] and "ecapa_v1" not in r["detail"] for r in rows)
                    with page.expect_response(lambda res: "/timeline?id=" + key in res.url):
                        page.select_option("#record", key)
                    expect(page.locator("#hits button")).to_have_count(len(timeline))
                    page.locator("#hits button").nth(timeline.index(anchor)).click()
                    page.get_by_role("button", name="Find this voice in other recordings").click()
                    candidates = page.locator("#voice-results button")
                    if not rows:
                        expect(page.locator("#voice-status")).to_have_text("No similar voice found in other recordings.")
                        expect(candidates).to_have_count(0)
                        continue
                    expect(candidates).to_have_count(len(rows))
                    target = rows[0]
                    candidates.first.click()
                    page.wait_for_function("""([id, at]) => {
                        const v = document.querySelector('video');
                        return v.currentSrc.endsWith('/source?id='+id) && !v.seeking &&
                               v.readyState >= 2 && Math.abs(v.currentTime-at)<0.2;
                    }""", arg=[target["recording"], target["start"]])
                    video = page.locator("video")
                    video.evaluate("v => v.play()")
                    page.wait_for_function("""at => {
                        const v = document.querySelector('video');
                        return v.currentTime > at + .35 && v.webkitAudioDecodedByteCount > 0;
                    }""", arg=target["start"])
                    video.evaluate("v => v.pause()")
                    expect(page.locator("#identity output")).to_have_text("Unknown")
                page.close()
        browser.close()
    assert cli("people") == before


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
