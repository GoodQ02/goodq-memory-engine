"""Exercise owner event creation, date review, paired playback and clearing in Chrome.

Run with the qualification environment's Playwright, Chrome and ffmpeg. Pass an
optional goodq executable to exercise its packaged reader using the same fixtures.
This seeds synthetic observations; it measures the reader, not model extraction.
"""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

from sightings_reader import open_fixture_moment, reader
from test_history import catalog, history, seed
from staging import digest


@contextmanager
def source_reader(root, mode):
    code = ("import reader,sys; from pathlib import Path; "
            "reader.serve(Path(sys.argv[1]), review_enabled=sys.argv[2]=='serve-review')")
    with subprocess.Popen([sys.executable, "-B", "-c", code, str(root), mode],
                          cwd=Path(history.__file__).parent, stdout=subprocess.PIPE, text=True) as proc:
        try:
            yield json.loads(proc.stdout.readline())["url"]
        finally:
            proc.terminate()


def check(exe=None):
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        seed(root)
        with closing(catalog.connect(root, True)) as db, db:
            for recording, color in (("early", "blue"), ("late", "green"), ("similar", "purple"), ("move", "brown")):
                path = root / (recording + ".mp4")
                subprocess.run([os.environ.get("GOODQ_FFMPEG", "ffmpeg"), "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                                "color=c=" + color + ":s=160x96:r=25:d=8", "-c:v", "libx264",
                                "-pix_fmt", "yuv420p", str(path)], check=True)
                db.execute("UPDATE recordings SET path=?,sha=?,duration=8 WHERE id=?", (str(path), digest(path), recording))
        server = (lambda mode: reader(exe, root, mode)) if exe else (lambda mode: source_reader(root, mode))
        browser = pw.chromium.launch(channel="chrome")
        played = {}
        for mode in ("serve-review", "serve", "serve-review"):
            with server(mode) as url:
                page = browser.new_page()
                page.goto(url)
                page.locator("#history-panel > summary").click()
                panel = page.locator("#history-panel")
                reference = panel.get_by_label("Reviewed object reference")
                reference.select_option("early-object")
                if not played:
                    page.locator("#record").select_option("move")
                    panel.get_by_text("Create a sourced event", exact=True).click()
                    panel.get_by_label("Event name").fill("The move")
                    for text in ("We moved", "OAK ROOM · May"):
                        page.locator("#hits").get_by_role("button", name=text, exact=False).click()
                        panel.get_by_role("button", name="Add open observation").click()
                    panel.get_by_role("button", name="Create event", exact=True).click()
                    expect(panel).to_contain_text("Insufficient evidence for sightings on both sides")
                    panel.get_by_text("Review event dates, place and recollection", exact=True).click()
                    panel.get_by_label("Event begins").select_option(index=1)
                    panel.get_by_label("Event ends").select_option(index=2)
                    panel.get_by_label("Place as identified by the owner").fill("Oak Room")
                    panel.get_by_label("Place source").select_option("move-ocr")
                    panel.get_by_label("Owner recollection", exact=True).fill("I remember moving in July.")
                    panel.get_by_role("button", name="Save event review").click()
                    expect(panel).to_contain_text("Reviewed sightings before and after the event")
                    for key, prefix in (("early", "Reference object"), ("late", "Owner-confirmed object")):
                        target = panel.get_by_role("button", name=prefix + " · " + key + ".mp4")
                        played[key] = open_fixture_moment(page, target, {"recording":key, "start":4})
                else:
                    panel.get_by_label("Owner-reviewed event").select_option(index=1)
                    expect(panel).to_contain_text("Reviewed sightings before and after the event")
                    expect(panel).to_contain_text("Owner recollection · I remember moving in July.")
                    if mode == "serve":
                        expect(panel.get_by_text("Review event dates, place and recollection")).to_have_count(0)
                        expect(panel.get_by_role("button", name="Owner-confirmed object")).to_have_count(1)
                    else:
                        panel.get_by_text("Review event dates, place and recollection", exact=True).click()
                        panel.get_by_role("button", name="Clear event review").click()
                        expect(panel).to_contain_text("Insufficient evidence for sightings on both sides")
                        expect(panel).not_to_contain_text("I remember moving in July.")
                page.close()
        browser.close()
        print(json.dumps({"synthetic_fixture":True, "presented_and_played_seconds":played,
                          "read_only_restart":True, "cleared_review_abstains":True}))


if __name__ == "__main__":
    check(*sys.argv[1:])
