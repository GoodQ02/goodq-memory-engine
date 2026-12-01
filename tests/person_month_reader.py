"""Save and reopen a person-filtered month on the two public person_month_fixtures clips."""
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


def assign_new(page,name):
    panel=page.locator("#identity")
    panel.get_by_label("Person",exact=True).select_option("new")
    panel.get_by_label("New name").fill(name)
    panel.get_by_role("button",name="Save identity").click()
    expect(panel.locator("output")).to_have_text(name)
    return int(panel.get_by_label("Person",exact=True).input_value())


def check(exe, source, dest):
    subprocess.run([exe, "backup", source, dest], check=True, stdout=subprocess.DEVNULL)

    def call(command, *args):
        return json.loads(subprocess.check_output([exe,command,dest,*map(str,args)]))

    records = {Path(r["path"]).stem:r for r in call("recordings")}
    visible, mention = records["Archival appearance"], records["Spoken mention"]
    unfiltered = {r["recording"] for r in call("open-month-view","1994-06")["results"]}
    assert {visible["id"], mention["id"]} <= unfiltered
    assert any(r["recording"]==mention["id"] and r["kind"]=="speech" for r in call("find","Barack Obama"))
    assert not any(r["kind"]=="face" for r in call("timeline",mention["id"]))
    # The inspected, silent archival insert is visible at 5 seconds. The narrator is synthetic.
    face, = [r for r in call("timeline",visible["id"]) if r["kind"]=="face" and abs(r["start"]-5)<0.02]
    assert all(face["id"] != row["id"] for p in call("people") for row in call("appearances",str(p["id"])))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        with reader(exe,dest,"serve-review") as url:
            page=browser.new_page()
            page.goto(url)
            page.locator("#record").select_option(visible["id"])
            page.locator("#hits button").filter(has_text="face").first.click()
            panel=page.locator("#identity")
            expect(panel.locator("output")).to_have_text("Unknown")
            person_id=assign_new(page,"Barack Obama")
            page.goto(url+"?month-view=1994-06")
            expect(page.locator("#status")).to_have_text(f"June 1994 · {len(unfiltered)} reviewed recordings")
            expect(page.locator("#hits")).to_contain_text("Spoken mention.mp4")
            page.get_by_label("Person appearing on screen").select_option(str(person_id))
            expect(page.locator("#hits li")).to_have_count(1)
            expect(page.locator("#hits")).to_contain_text("Archival appearance.mp4")
            page.get_by_role("button",name="Save view",exact=True).click()
            expect(page.get_by_role("link",name="June 1994 · Barack Obama",exact=True)).to_be_visible()
            page.locator("#hits").get_by_role("button",name="Appearance · ",exact=False).click()
            assign_new(page,"Mistaken identity")
            expect(page.locator("#hits li")).to_have_count(0)
            panel.get_by_label("Person",exact=True).select_option(str(person_id))
            panel.get_by_role("button",name="Save identity").click()
            expect(panel.locator("output")).to_have_text("Barack Obama")
            expect(page.locator("#hits li")).to_have_count(1)
            panel.get_by_role("button",name="Undo last assignment").click()
            expect(panel.locator("output")).to_have_text("Mistaken identity")
            expect(page.locator("#hits li")).to_have_count(0)
            panel.get_by_role("button",name="Undo last assignment").click()
            expect(panel.locator("output")).to_have_text("Barack Obama")
            expect(page.locator("#hits li")).to_have_count(1)
            expect(panel.locator("ol li")).to_have_count(5)
            page.locator("#record").select_option(mention["id"])
            page.locator("#hits button").filter(has_text="· voice").first.click()
            expect(panel.locator("output")).to_have_text("Unknown")
            voice_id=assign_new(page,"Synthetic narrator")
            page.close()
        browser.close()
        # A fresh browser and a separately opened, read-only library must recover the same criteria.
        browser=pw.chromium.launch(channel="chrome")
        with reader(exe,dest,"serve") as url:
            page=browser.new_page()
            page.goto(url)
            assert {r["kind"] for r in call("appearances",voice_id)}=={"voice"}
            assert call("find-month","June 1994",voice_id)["results"]==[]
            page.get_by_role("link",name="June 1994 · Barack Obama",exact=True).click()
            expect(page.get_by_label("Person appearing on screen")).to_have_value(str(person_id))
            expect(page.locator("#hits li")).to_have_count(1)
            expect(page.locator("#hits")).not_to_contain_text("Spoken mention")
            expect(page.locator("#hits")).to_contain_text("Day unresolved")
            saved=next(v for v in call("month-views") if v.get("person",{}).get("id")==person_id)
            hit,=call("open-month-view",saved["key"])["results"]
            assert hit["recording"]==visible["id"] and hit["parts"]=={"year":1994,"month":6,"day":None}
            appearance,=hit["appearances"]
            assert appearance["id"]==face["id"] and appearance["kind"]=="face"
            assert appearance["detail"]["frame_id"]==face["detail"]["frame_id"]
            assert hit["spoken"]["date"]=="1994-06-12" and hit["on_screen"]["date"]=="1994-06-18"
            playback={}
            for title,obs in [("Appearance",appearance),("Spoken",hit["spoken"]),("On screen",hit["on_screen"])]:
                page.locator("#hits").get_by_role("button",name=title+" · ",exact=False).click()
                page.wait_for_function("""({id,t})=>{const v=document.querySelector('video');
                    return v.getAttribute('src')==='/source?id='+id && v.readyState>=2 &&
                           !v.seeking && Math.abs(v.currentTime-t)<0.05}""",
                    arg={"id":visible["id"],"t":obs["start"]})
                actual=page.locator("video").evaluate("""async v=>{
                    const next=new Promise(ok=>v.requestVideoFrameCallback((_,m)=>ok(m.mediaTime)));
                    await v.play(); const t=await next; v.pause(); return t}""")
                assert abs(actual-obs["start"])<=0.081
                playback[title]={"target":obs["start"],"played":actual}
                if title=="Appearance":
                    expect(page.locator("#box")).to_be_visible()
                    expect(page.locator("#identity output")).to_have_text("Barack Obama")
                    expect(page.locator("#identity ol li")).to_have_count(5)
                    expect(page.get_by_role("button",name="Save identity")).to_have_count(0)
                    with tempfile.TemporaryDirectory() as tmp:
                        png=Path(tmp)/"appearance.png"
                        png.write_bytes(urlopen(page.locator("#frame").evaluate("i=>i.src")).read())
                        rgb=pixels(png,0)
                        assert rgb==pixels(visible["path"],round(obs["start"]*25))
                        frame_sha=hashlib.sha256(rgb).hexdigest()
            page.close()
        browser.close()
    print(json.dumps({"view":saved,"unfiltered_recordings":sorted(Path(r["path"]).name for r in records.values() if r["id"] in unfiltered),
                      "recording":Path(visible["path"]).name,"recording_sha256":visible["sha"],
                      "appearance_id":appearance["id"],"appearance_rgb_sha256":frame_sha,"playback":playback,
                      "parts":hit["parts"],"excluded_spoken_mention":Path(mention["path"]).name},indent=2))


if __name__=="__main__":
    check(*sys.argv[1:])
