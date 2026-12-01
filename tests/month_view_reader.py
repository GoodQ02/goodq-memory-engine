"""Search, save, restart and verify both playable citations for each reviewed June clip."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

from ocr_slice import pixels
from sightings_reader import reader


def check(exe, fixture_library, destination):
    subprocess.run([exe, "backup", fixture_library, destination], check=True, stdout=subprocess.DEVNULL)
    def call(command, *args):
        return json.loads(subprocess.check_output([exe,command,destination,*args]))
    records = {Path(row["path"]).stem:row for row in call("recordings")}
    assert set(records)=={"June camera test","June station","July picnic","Unreviewed June"}
    # The control really contains June dates in both original modalities.
    control = call("filming-dates", records["Unreviewed June"]["id"])
    assert not control["decisions"]
    assert {r["kind"] for r in control["candidates"] if any(d.startswith("1994-06") for d in r["dates"])}=={"speech","ocr"}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        with reader(exe,destination,"serve-review") as url:
            page=browser.new_page()
            page.goto(url)
            expect(page.locator("#record option")).to_have_count(4)
            page.get_by_label("Search library by").select_option("month")
            page.get_by_label("Month and year").fill("June 1994")
            page.get_by_role("button",name="Search",exact=True).click()
            expect(page.locator("#hits li")).to_have_count(1)
            expect(page.locator("#hits")).to_contain_text("June camera test.mp4")
            page.get_by_role("button",name="Save view",exact=True).click()
            expect(page.get_by_role("link",name="June 1994")).to_be_visible()
            page.close()
        # A later review must enter the saved view, even when filed with the reader closed.
        key=records["June station"]["id"]
        state=call("filming-dates",key)
        assert not state["decisions"]
        speech=next(r for r in state["candidates"] if "1994-06-05" in r["dates"])
        screen=next(r for r in state["candidates"] if "1994-06-09" in r["dates"])
        call("review-month",key,speech["id"],"1994-06-05",screen["id"],"1994-06-09")
        with reader(exe,destination,"serve") as url:
            page=browser.new_page()
            page.goto(url)
            page.get_by_role("link",name="June 1994").click()
            expect(page.locator("#status")).to_have_text("June 1994 · 2 reviewed recordings")
            expect(page.locator("#hits li")).to_have_count(2)
            expect(page.get_by_role("button",name="Save view",exact=True)).to_have_count(0)
            data=call("open-month-view","1994-06")
            assert len(data["results"])==2
            report=[]
            for name in ("June camera test","June station"):
                recording=records[name]
                row=next(r for r in data["results"] if r["recording"]==recording["id"])
                assert row["parts"]=={"year":1994,"month":6,"day":None} and row["precision"]=="month"
                hit=page.locator("#hits li").filter(has_text=name+".mp4")
                expect(hit).to_contain_text("Day unresolved")
                played={}
                for field,label in (("spoken","Spoken"),("on_screen","On screen")):
                    source=row[field]
                    hit.get_by_role("button",name=label+" · "+source["date"],exact=False).click()
                    page.wait_for_function("""({id,t})=>{const v=document.querySelector('video');
                        return v.getAttribute('src')==='/source?id='+id && v.readyState>=2 &&
                               !v.seeking && Math.abs(v.currentTime-t)<0.05}""",
                        arg={"id":recording["id"],"t":source["start"]})
                    actual=page.locator("video").evaluate("""async v=>{
                        const next=new Promise(ok=>v.requestVideoFrameCallback((_,m)=>ok(m.mediaTime)));
                        await v.play(); const t=await next; v.pause(); return t}""")
                    assert abs(actual-source["start"])<=0.081,(name,source,actual)
                    played[field]={"source_date":source["date"],"source_seconds":source["start"],"played_seconds":actual}
                with tempfile.TemporaryDirectory() as tmp:
                    png=Path(tmp)/"overlay.png"
                    png.write_bytes(urlopen(page.locator("#frame").evaluate("i=>i.src")).read())
                    rgb=pixels(png,0)
                    assert rgb==pixels(recording["path"],round(row["on_screen"]["start"]*25))
                report.append({"file":name+".mp4","sha256":recording["sha"],"parts":row["parts"],
                               "moments":played,"overlay_rgb_sha256":hashlib.sha256(rgb).hexdigest()})
            expect(page.locator("#hits")).not_to_contain_text("Unreviewed June")
            expect(page.locator("#hits")).not_to_contain_text("July picnic")
            page.close()
        browser.close()
    print(json.dumps({"view":call("month-views"),"before_save":["June camera test.mp4"],
                      "after_restart":report,"excluded":["Unreviewed June.mp4","July picnic.mp4"]},indent=2))


if __name__=="__main__":
    check(*sys.argv[1:])
