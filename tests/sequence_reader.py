"""Exercise order, correction, bookmark reload and withdrawal on the public A/B/C audit fixtures.

Run: python tests/sequence_reader.py EXE AUDIT_LIBRARY
Use '-' for EXE to run the source reader. All edits occur on a disposable backup.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from time import monotonic
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from sightings_reader import open_fixture_moment, reader

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import catalog
import sequence
from snapshot import backup


@contextmanager
def source_reader(library):
    with subprocess.Popen([sys.executable, "-B", SRC/"app.py", "-", "serve-review", library],
                          stdout=subprocess.PIPE, text=True) as process:
        try:
            yield json.loads(process.stdout.readline())["url"]
        finally:
            process.terminate()


def check(exe, source):
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        library = Path(tmp)/"library"
        backup(Path(source).resolve(), library)
        records = {Path(r["path"]).name:r["id"] for r in catalog.recordings(library)}
        assert {"A.mp4", "B.mp4", "C.mp4"} == set(records)
        recording = records["A.mp4"]
        service = source_reader(library) if exe == "-" else reader(exe, library, "serve-review")
        with service as url, pw.chromium.launch(channel="chrome") as browser:
            page = browser.new_page()
            page.goto(url)
            panel = page.locator("#sequence-panel")
            panel.locator("summary").click()
            a, b = panel.get_by_label("Object A"), panel.get_by_label("Object B")
            run = panel.get_by_role("button", name="Compare first sightings")
            report = {}

            def compare(first, second):
                a.fill(first)
                b.fill(second)
                with page.expect_response(lambda r: "/sequence?" in r.url) as fresh:
                    run.click()
                assert fresh.value.ok and fresh.value.headers.get("cache-control") == "no-store"
                expect(panel.get_by_role("link")).to_be_visible()

            row_a = panel.locator("li").filter(has_text="A.mp4")
            row_b = panel.locator("li").filter(has_text="B.mp4")
            compare("cup", "cat")
            expect(row_a).to_contain_text("cup before cat")
            expect(row_b).to_contain_text("cat before cup")
            expect(panel.locator("li").filter(has_text="C.mp4")).to_contain_text("Order unknown")
            moments = sequence.compare(library, "cup", "cat", recording)["results"][0]
            for field in ("b", "a"):
                moment = moments[field]
                begin = monotonic()
                actual = open_fixture_moment(page, row_a.locator('[data-evidence="' + moment["id"] + '"]'), moment)
                expect(page.locator("#frame")).to_be_visible()
                assert parse_qs(urlsplit(page.locator("#frame").get_attribute("src")).query)["frame"] == [
                    str(moment["detail"]["frame_id"])]
                report[field] = {"id":moment["id"], "presented_seconds":actual,
                                 "clicks_from_result":1, "seek_and_play_check_seconds":round(monotonic()-begin,3)}
            compare("cat", "cup")
            expect(row_a).to_contain_text("cup before cat")
            expect(row_b).to_contain_text("cat before cup")
            compare("cup", "dining table")
            expect(row_a).to_contain_text("same sampled time")
            compare("dog", "cat")
            expect(row_a).to_contain_text("No sampled sighting of dog.")
            expect(row_a.get_by_role("button", name="Spoken mention", exact=False)).to_contain_text("dog stayed home")
            expect(row_b.get_by_role("button", name="Spoken mention", exact=False)).to_have_count(0)

            panel.get_by_label("Compare within").select_option(label="A.mp4")
            compare("cup", "cat")
            bookmark = panel.get_by_role("link").get_attribute("href")
            query = parse_qs(urlsplit(bookmark).query)
            assert query == {"sequence-a":["cup"], "sequence-b":["cat"], "sequence-recording":[recording]}
            expect(panel.locator("li")).to_have_count(1)
            begin = monotonic()
            row_a.locator('[data-evidence="' + moments["a"]["id"] + '"]').click()
            editor = page.locator("#text-review")
            editor.locator("summary").click()
            editor.get_by_label("Owner correction").fill("cat")
            with page.expect_response(lambda r: "/sequence?" in r.url):
                editor.get_by_role("button", name="Save correction").click()
            expect(row_a).to_contain_text("cat before cup")
            report["correct"] = {"clicks_from_result":3, "includes_fill":True,
                                 "automation_seconds":round(monotonic()-begin,3)}
            with page.expect_response(lambda r: "/sequence?" in r.url):
                page.reload()
            expect(row_a).to_contain_text("cat before cup")
            expect(row_a.get_by_role("button", name="Sighting · cat", exact=False)).to_contain_text("owner-corrected")
            catalog.withdraw(library, recording)
            with page.expect_response(lambda r: "/sequence?" in r.url):
                page.goto(bookmark)
            expect(panel.locator("li")).to_have_count(0)
            expect(panel.get_by_role("status")).to_contain_text("No published recording in this scope.")
            report["bookmark"] = "same scoped URL returned the correction and then excluded the withdrawn recording"
            print(json.dumps(report, indent=2))


if __name__ == "__main__":
    check(*sys.argv[1:])
