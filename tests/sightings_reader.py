"""Review public object sightings in Chrome and reopen both source moments.

Uses the fixture library described in sightings.py, plus Playwright and psutil.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

import psutil
from playwright.sync_api import sync_playwright, expect


@contextmanager
def reader(exe, library, mode):
    process = subprocess.Popen([exe, mode, library], stdout=subprocess.PIPE, text=True)
    try:
        yield json.loads(process.stdout.readline())["url"]
    finally:
        processes = psutil.Process(process.pid).children(recursive=True)
        process.terminate()
        for child in reversed(processes):
            if child.is_running():
                child.terminate()
        process.wait(timeout=10)


def open_fixture_moment(page, button, source):
    """Check the presented seek frame of a 25 fps fixture, then confirm ordinary playback advances."""
    video = page.locator("video")
    video.evaluate("""v => {
        v.fixtureFrame = null;
        const observe = (_, frame) => {
            v.fixtureFrame = {src: v.currentSrc, pts: frame.mediaTime};
            v.fixtureCallback = v.requestVideoFrameCallback(observe);
        };
        v.fixtureCallback = v.requestVideoFrameCallback(observe);
    }""")
    try:
        button.click()
        frame = page.wait_for_function("""({id,t}) => {
            const v = document.querySelector('video'), frame = v.fixtureFrame;
            return v.paused && !v.seeking && v.readyState >= 2 && frame &&
                v.getAttribute('src') === '/source?id='+id && frame.src === v.currentSrc &&
                Math.abs(v.currentTime-t) < 0.05 && Math.abs(frame.pts-t) <= 0.0401 && frame;
        }""", arg={"id":source["recording"], "t":source["start"]}).json_value()
        video.evaluate("v => v.play()")
        page.wait_for_function("""t => {
            const v = document.querySelector('video');
            return !v.paused && v.fixtureFrame.pts > t;
        }""", arg=frame["pts"])
        return frame["pts"]
    finally:
        video.evaluate("v => {v.pause(); v.cancelVideoFrameCallback(v.fixtureCallback)}")


def play(page, name):
    result = page.locator("video").evaluate("""async v => {
        v.muted = true;
        const next = new Promise(done => v.requestVideoFrameCallback((_,m)=>done(m.mediaTime)));
        await v.play(); const t=await next; v.pause(); return {time:t,src:v.getAttribute('src')};
    }""")
    assert 4.9 <= result["time"] <= 5.3, result
    assert name == page.locator("#record option:checked").inner_text()
    assert result["src"].endswith(page.locator("#record").input_value())
    expect(page.locator("#box")).to_be_visible()
    return result["time"]


def main(exe, source):
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        library = Path(tmp) / "library"
        subprocess.run([exe, "backup", source, library], check=True, stdout=subprocess.DEVNULL)
        browser = pw.chromium.launch(channel="chrome", headless=True)
        with reader(exe, library, "serve-review") as url:
            invalid_origin = urllib.request.Request(url+"review-sighting",data=b"{}",
                headers={"Content-Type":"application/json","Origin":"https://example.invalid"})
            try:
                urllib.request.urlopen(invalid_origin)
            except urllib.error.HTTPError as e:
                assert e.code == 403
            else:
                raise AssertionError("review accepted an unrelated origin")
            page = browser.new_page()
            page.goto(url)
            page.locator("#record").select_option(label="reference.mp4")
            ref = page.locator("#hits button").filter(has_text="00:00:05.").filter(has_text="object").filter(has_text="tie")
            # A flag is also mislabeled tie. Select the detection inside the presenter's jacket.
            expect(ref.first).to_be_visible()
            for item in ref.all():
                item.click()
                expect(page.locator("#box")).to_be_visible()
                if page.locator("#box").evaluate("b=>parseFloat(b.style.left)>30"):
                    break
            else:
                raise AssertionError("reference tie was not shown")
            page.get_by_role("button", name="Find this object in other recordings").click()
            for name, action, state in [("return.mp4","Confirm","confirmed"),("control.mp4","Reject","rejected")]:
                items = page.locator("#candidates li").filter(has_text=name+" · 00:00:05.")
                expect(items.first).to_be_visible()
                for li in items.all():
                    li.locator("button").first.click()
                    if page.locator("#box").evaluate("b=>parseFloat(b.style.left)>30"):
                        break
                else:
                    raise AssertionError(name)
                li.get_by_role("button", name=action, exact=True).click()
                expect(li.locator("span")).to_contain_text(state)
            page.close()
        with reader(exe, library, "serve") as url:
            page = browser.new_page()
            page.goto(url)
            expect(page.locator("#saved")).to_be_visible()
            page.locator("#saved").select_option(index=1)
            readings = {}
            for name, state in [("return.mp4","confirmed"),("control.mp4","rejected")]:
                li = page.locator("#candidates li").filter(has_text=state)
                expect(li).to_have_count(1)
                li.locator("button").click()
                page.wait_for_function("document.querySelector('video').readyState>=2 && Math.abs(document.querySelector('video').currentTime-5)<0.1")
                readings[name] = play(page,name)
            request=urllib.request.Request(url+"review-sighting",data=b"{}",headers={"Content-Type":"application/json","Origin":url.rstrip("/")})
            try:
                urllib.request.urlopen(request)
            except urllib.error.HTTPError as e:
                assert e.code == 403
            else:
                raise AssertionError("reader accepted a write")
            print(json.dumps({"reopened_playback_seconds":readings}))
            page.close()
        browser.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
