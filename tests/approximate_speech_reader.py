"""Exercise spoken suggestions on promoted public films and the eight-frame OCR library."""
import hashlib
import json
import subprocess
from pathlib import Path
import sys
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
from sightings_reader import open_fixture_moment, reader

# Frozen before choosing the ranking rule. The compass recording and the teapot query
# are independent of the film near-match and its absent-phrase control.
CASES = (
    ("memory overwrite complete", "tears-public.mp4", "Memory override complete!", 535, 542),
    ("quantum marmalade", None, None, None, None),
    ("pack a blue compass", "hold-speaker.mp4", "Pack the cobalt compass.", 4, 6.4),
    ("ceramic teapot warranty", None, None, None, None),
)


def fingerprint(library):
    files = {}
    for path in library.rglob("*"):
        if path.is_file():
            files[str(path.relative_to(library))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def search(page, phrase):
    page.locator("#query").fill(phrase)
    with page.expect_response(lambda r: "/find?q=" in r.url) as response:
        page.get_by_role("button", name="Search", exact=True).click()
    return response.value.json()


def exact_control(page, exe, library, phrase, kind, lo, hi):
    rows = search(page, phrase)
    assert rows == json.loads(subprocess.check_output([exe, "find", library, phrase]))
    buttons = page.locator("#hits button")
    expect(buttons).to_have_count(len(rows))
    for idx, row in enumerate(rows):
        expect(buttons.nth(idx)).to_contain_text(row["text"])
    target = rows[0]
    assert target["kind"] == kind and lo <= target["start"] < hi
    assert lo <= open_fixture_moment(page, buttons.first, target) < hi
    expect(page.get_by_role("button", name="Find similar speech")).to_be_hidden()


def check(exe, library, overlay):
    before = [fingerprint(lib) for lib in (library, overlay)]
    samples = []
    with sync_playwright() as pw:
        for session in range(2):
            with reader(exe, library, "serve") as url:
                browser = pw.chromium.launch(channel="chrome")
                page = browser.new_page()
                page.goto(url)
                records = {r["id"]: r["name"] for r in json.load(urlopen(url+"recordings"))}
                for i, case in enumerate((*CASES, CASES[0])):
                    phrase, file, transcript, lo, hi = case
                    assert search(page, phrase) == []
                    expect(page.locator("#status")).to_have_text("0 exact matches")
                    trigger = page.get_by_role("button", name="Find similar speech")
                    start = time.perf_counter()
                    with page.expect_response(lambda r: "/similar-speech?" in r.url, timeout=90000) as response:
                        trigger.click()
                    reply = response.value
                    assert reply.ok, reply.status
                    rows = reply.json()
                    elapsed = time.perf_counter() - start
                    buttons = page.locator("#hits button")
                    expect(buttons).to_have_count(len(rows))
                    if file:
                        hit, = rows
                        assert hit["kind"] == "speech" and records[hit["recording"]] == file
                        assert hit["text"] == transcript
                        expect(buttons.first).to_contain_text("Approximate spoken match")
                        expect(buttons.first).to_contain_text(transcript)
                        assert lo <= open_fixture_moment(page, buttons.first, hit) < hi
                    else:
                        assert rows == []
                        expect(page.locator("#status")).to_contain_text("No similar speech found")
                    samples.append(dict(session=session+1, query=phrase, repeat=i==len(CASES),
                                        seconds=round(elapsed,3), hits=len(rows),
                                        start=rows[0]["start"] if rows else None))
                exact_control(page, exe, library, "robot hand", "speech", 29, 36)
                browser.close()
        with reader(exe, overlay, "serve") as url:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page()
            page.goto(url)
            exact_control(page, exe, overlay, "COPPER LANTERN", "ocr", 2.32, 2.64)
            browser.close()
    assert before == [fingerprint(lib) for lib in (library, overlay)]
    print(json.dumps(samples, indent=2))


if __name__ == "__main__":
    check(*(Path(arg).resolve() for arg in sys.argv[1:]))
