"""Verify month-only filing, source playback and the saved OCR pixels after a reader restart."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

from ocr_slice import pixels
from sightings_reader import reader


def check(exe, source, destination):
    # Keep this verified copy so the owner can revisit the exact decisions.
    subprocess.run([exe,"backup",source,destination],check=True,stdout=subprocess.DEVNULL)
    job, = json.loads(subprocess.check_output([exe,"recordings",destination]))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        with reader(exe,destination,"serve-review") as origin:
            page=browser.new_page()
            page.goto(origin)
            expect(page.locator("#record option")).to_have_count(1)
            page.get_by_text("Filming dates",exact=True).click()
            expect(page.locator("#date-status")).to_contain_text("days disagree")
            page.get_by_role("button",name="Save month and year").click()
            expect(page.locator("#saved-dates h3")).to_have_text("June 1994")
            page.get_by_role("button",name="Clear decision").click()
            expect(page.locator("#saved-dates h3")).to_have_count(0)
            page.get_by_role("button",name="Save month and year").click()
            expect(page.locator("#saved-dates")).to_contain_text("Day unresolved")
            page.close()
        with reader(exe,destination,"serve") as origin:
            page=browser.new_page()
            page.goto(origin)
            expect(page.locator("#record option")).to_have_count(1)
            page.get_by_text("Filming dates",exact=True).click()
            expect(page.locator("#saved-dates")).to_contain_text("Day unresolved")
            expect(page.get_by_role("button",name="Save month and year")).to_have_count(0)
            api=json.load(urlopen(origin+"filming-dates?id="+job["id"]))
            d,=api["decisions"]
            assert d["parts"]=={"year":1994,"month":6,"day":None}
            playback={}
            for field,title,date in [("spoken","Spoken","1994-06-12"),("on_screen","On screen","1994-06-18")]:
                obs=d[field]
                page.get_by_role("button",name=title+" · "+date,exact=False).click()
                page.wait_for_function("""t=>{const v=document.querySelector('video');
                    return v.readyState>=2 && !v.seeking && Math.abs(v.currentTime-t)<0.05}""",arg=obs["start"])
                pts=page.locator("video").evaluate("""async v=>{
                    const next=new Promise(ok=>v.requestVideoFrameCallback((_,m)=>ok(m.mediaTime)));
                    await v.play();const t=await next;v.pause();return t}""")
                assert abs(pts-obs["start"])<=0.081,(pts,obs)
                playback[field]=pts
            expect(page.locator("#frame")).to_be_visible()
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"overlay.png"
                path.write_bytes(urlopen(page.locator("#frame").evaluate("img=>img.src")).read())
                frame=pixels(path,0)
                assert frame==pixels(job["path"],round(d["on_screen"]["start"]*25))
            page.close()
        browser.close()
    print(json.dumps({"source_sha256":job["sha"],"decision":d,"reopened_playback_seconds":playback,
                      "overlay_rgb_sha256":hashlib.sha256(frame).hexdigest()},indent=2))


if __name__=="__main__":
    check(*sys.argv[1:])
