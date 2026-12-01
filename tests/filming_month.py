"""Acceptance for a conflicting spoken date and camera overlay in filming_date_fixture.py."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile


def check(exe, source):
    with tempfile.TemporaryDirectory() as tmp:
        library = Path(tmp) / "library"
        subprocess.run([exe, "backup", source, library], check=True, stdout=subprocess.DEVNULL)
        def call(action, *args):
            return json.loads(subprocess.check_output([exe, action, library, *args]))

        job, = call("recordings")
        key = job["id"]
        state = call("filming-dates", key)
        assert state["decisions"] == []
        speech = next(r for r in state["candidates"] if r["kind"] == "speech" and "1994-06-12" in r["dates"])
        overlay = next(r for r in state["candidates"] if r["kind"] == "ocr" and "1994-06-18" in r["dates"])
        assert speech["start"] < 6 and 8 <= overlay["start"] <= 13
        args = [key, speech["id"], "1994-06-12", overlay["id"], "1994-06-18"]
        saved = call("review-month", *args)
        assert saved["parts"] == {"year": 1994, "month": 6, "day": None}
        assert saved["precision"] == "month"
        call("review-month", *args)
        assert call("filming-dates", key)["decisions"] == [saved]
        assert saved["spoken"]["id"] == speech["id"] and saved["on_screen"]["id"] == overlay["id"]
        for bad in ([key,speech["id"],"1994-07-12",overlay["id"],"1994-06-18"],
                    [key,overlay["id"],"1994-06-18",overlay["id"],"1994-06-18"]):
            assert subprocess.run([exe,"review-month",library,*bad],capture_output=True).returncode
        assert call("export", key)["filming_dates"] == [saved]
        call("withdraw", key)
        assert subprocess.run([exe,"filming-dates",library,key],capture_output=True).returncode
        call("promote",key)
        assert call("filming-dates",key)["decisions"] == [saved]
        restored = Path(tmp)/"restored"
        call("backup",restored)
        assert json.loads(subprocess.check_output([exe,"filming-dates",restored,key]))["decisions"] == [saved]
        call("forget",key,job["sha"])
        assert not call("recordings")


if __name__ == "__main__":
    check(*sys.argv[1:])
