"""Check claims, caption correction and read-only reopening on the A/B/C public corpus."""
import json
from pathlib import Path
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

from sightings_reader import reader
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from snapshot import backup


def check(exe, source, mixed=None):
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
        library = Path(temp) / "library"
        backup(Path(source).resolve(), library)
        with pw.chromium.launch(channel="chrome") as browser:
            for mode in ("serve-review", "serve"):
                with reader(exe, library, mode) as origin:
                    page = browser.new_page()
                    page.goto(origin)
                    page.locator("#ask-panel summary").click()
                    def ask(question):
                        page.locator("#question").fill(question)
                        with page.expect_response(lambda r: "/ask?" in r.url, timeout=90000) as reply:
                            page.locator("#ask-form button").click()
                        assert reply.value.ok
                        return reply.value.json()
                    if mode == "serve-review":
                        result = ask("Who drank the coffee?")
                        assert all(c["status"] == "unsupported" for c in result["claims"])
                        assert {c["kind"] for c in result["claims"]} == {"action","actor_identity"}
                        expect(page.locator("#answer")).to_contain_text("actor identity")
                        dates = ask("When was Oak Room filmed?")
                        assert all(c["status"] == "unsupported" for c in dates["claims"])
                        reply = ask("Is there album cover art?")
                        assert reply["status"] != "supported"
                        hit = page.locator("#answer button").filter(has_text="Model-generated description").first
                        hit.click()
                        expect(page.locator("#frame")).to_be_visible()
                        page.locator("#text-review summary").click()
                        original = page.locator("#corrected-text").input_value()
                        assert "album" in original.casefold()
                        corrected = "City skyline with the title 40 YEARS LATER"
                        page.locator("#corrected-text").fill(corrected)
                        page.locator("#correct-text").click()
                        expect(page.locator("#correction-status")).to_have_text("Correction saved.", timeout=30000)
                    else:
                        answer = ask("City skyline with the title")
                        assert any(r["text"] == corrected and r["original"] == original
                                   and r["review_state"] == "owner_corrected" for r in answer["citations"])
                        page.locator("#answer button").filter(has_text=corrected).first.click()
                        expect(page.locator("#chosen")).to_contain_text(corrected)
                        expect(page.locator("#earlier-text")).to_contain_text(original)
                        expect(page.locator("#text-review")).to_be_hidden()
                    page.close()
            if mixed:
                with reader(exe, mixed, "serve") as origin:
                    page = browser.new_page()
                    page.goto(origin)
                    page.locator("#ask-panel summary").click()
                    query = "What did they say about the animal left at home?"
                    page.locator("#question").fill(query)
                    with page.expect_response(lambda r: "/ask?" in r.url, timeout=90000) as result:
                        page.locator("#ask-form button").click()
                    answer = result.value.json()
                    assert answer["status"] == "related_passages"
                    assert all(c["status"] == "unsupported" for c in answer["claims"])
                    hits = page.locator("#answer button")
                    expect(hits.filter(has_text="dog stayed home")).to_have_count(1)
                    expect(hits.filter(has_text="bicycle stayed at home")).to_have_count(1)
                    expect(page.locator("#answer")).to_contain_text("Compare the quoted passages")
                    strict = page.request.get(origin.rstrip("/")+"/similar-speech", params={"q":query})
                    assert strict.ok and strict.json() == []
                    page.close()
    print(json.dumps({"unsupported_actor_and_date":True, "corrected_caption":corrected,
                      "original_visible_on_read_only_reopen":True, "mixed_library_checked":bool(mixed)}))


if __name__ == "__main__":
    check(*sys.argv[1:])
