"""File two intervals of the public compilation and reopen the person's saved results."""
import json
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright
from sightings_reader import reader
from person_month_reader import assign_new


def check(exe, original, library):
    subprocess.run([exe,"backup",original,library],check=True,stdout=subprocess.DEVNULL)
    def call(cmd,*args):
        return json.loads(subprocess.check_output([exe,cmd,library,*map(str,args)]))
    rec, = call("recordings")
    face, = [r for r in call("timeline",rec["id"]) if r["kind"]=="face" and abs(r["start"]-5)<0.05]
    assert any(r["kind"]=="speech" and r["start"]>=14 for r in call("find","Barack Obama"))
    assert call("people")==[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        with reader(exe,library,"serve-review") as url:
            page=browser.new_page()
            page.goto(url)
            page.locator("#hits button").filter(has_text="· face").first.click()
            expect(page.locator("#identity output")).to_have_text("Unknown")
            person=assign_new(page,"Barack Obama")
            page.get_by_text("Filming dates",exact=True).click()
            for i,month in enumerate(("June","July")):
                page.locator("#spoken-date").select_option(str(i))
                page.locator("#overlay-date").select_option(str(i))
                page.get_by_label("Limit to a recording interval").check()
                page.get_by_label("Start (seconds)",exact=True).fill(str(i*14))
                page.get_by_label("End (seconds)",exact=True).fill(str((i+1)*14))
                page.get_by_role("button",name="Save month and year").click()
                expect(page.locator("#saved-dates h3")).to_have_count(i+1)
            page.get_by_label("Search library by").select_option("month")
            page.get_by_label("Person appearing on screen").select_option(str(person))
            for month,count in (("June",1),("July",0)):
                page.locator("#query").fill(month+" 1994")
                page.get_by_role("button",name="Search",exact=True).click()
                expect(page.locator("#status")).to_contain_text(month+" 1994")
                expect(page.locator("#hits li")).to_have_count(count)
                page.get_by_role("button",name="Save view").click()
                expect(page.get_by_role("link",name=month+" 1994 · Barack Obama",exact=True)).to_be_visible()
        browser.close()
        with reader(exe,library,"serve") as url:
            browser=pw.chromium.launch(channel="chrome")
            page=browser.new_page()
            page.goto(url)
            page.get_by_role("link",name="July 1994 · Barack Obama").click()
            expect(page.locator("#status")).to_contain_text("0 reviewed recordings")
            page.get_by_role("link",name="June 1994 · Barack Obama").click()
            expect(page.locator("#hits li")).to_have_count(1)
            expect(page.locator("#hits")).to_contain_text("Day unresolved")
            hit,=call("open-month-view",f"1994-06/person/{person}")["results"]
            assert hit["interval"]=={"start":0,"end":14} and hit["parts"]["day"] is None
            assert call("open-month-view",f"1994-07/person/{person}")["results"]==[]
            played={}
            for label,obs in (("Appearance",face),("Spoken",hit["spoken"]),("On screen",hit["on_screen"])):
                page.locator("#hits").get_by_role("button",name=label+" · ").click()
                page.wait_for_function("""t=>{let v=document.querySelector('video');return v.readyState>=2&&!v.seeking&&Math.abs(v.currentTime-t)<0.05}""",arg=obs["start"])
                t=page.locator("video").evaluate("""async v=>{const tick=new Promise(r=>v.requestVideoFrameCallback((_,m)=>r(m.mediaTime)));await v.play();const t=await tick;v.pause();return t}""")
                assert abs(t-obs["start"])<0.081 and 0<=t<14
                played[label]=t
            page.locator("video").evaluate("async v=>{v.currentTime=13.8; await v.play()}")
            page.wait_for_function("()=>{const v=document.querySelector('video');return v.paused && Math.abs(v.currentTime-14)<0.05}")
            browser.close()
    print(json.dumps({"source_sha":rec["sha"],"interval":hit["interval"],"parts":hit["parts"],
                      "played":played,"july_person_results":0},indent=2))


if __name__=="__main__":
    check(*sys.argv[1:])
