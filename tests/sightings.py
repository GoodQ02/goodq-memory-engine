"""CLI acceptance on three separately ingested public clips, using a disposable backup.

Use the March 14, 2009 White House address at 30s (reference.mp4) and 65s
(return.mp4), and the November 28 address at 30s (control.mp4). Extract eight
seconds each at 640 pixels wide. The striped necktie recurs only in March.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def main(exe, source):
    with tempfile.TemporaryDirectory() as tmp:
        library = Path(tmp) / "library"
        subprocess.run([exe, "backup", source, library], check=True, stdout=subprocess.DEVNULL)

        def call(command, *args):
            return json.loads(subprocess.check_output([exe, command, library, *args]))

        recordings = {Path(r["path"]).stem: r for r in call("recordings")}
        def tie_at_five(name):
            rows = call("timeline", recordings[name]["id"])
            return min((r for r in rows if r["kind"] == "object" and r["text"] == "tie"
                        and 200 < r["detail"]["bbox"][0] < 280),
                       key=lambda r: abs(r["start"] - 5))

        reference = tie_at_five("reference")["id"]
        candidates = call("sightings", reference)
        assert candidates[0]["recording"] == recordings["return"]["id"]
        assert 200 < candidates[0]["detail"]["bbox"][0] < 280
        assert all(r["recording"] != recordings["reference"]["id"] for r in candidates)
        decisions = {}
        for name, decision in [("return", "confirmed"), ("control", "rejected")]:
            row = tie_at_five(name)
            assert any(c["id"] == row["id"] for c in candidates)
            decisions[row["id"]] = decision
            call("review-sighting", reference, row["id"], decision)
        def reviewed():
            return {r["id"]: r["decision"] for r in call("sightings", reference)
                    if r["decision"] != "candidate"}
        assert reviewed() == decisions
        assert reference in [r["id"] for r in call("sighting-references")]
        exported = call("export", recordings["reference"]["id"])["sighting_reviews"]
        assert {r["candidate"]: r["decision"] for r in exported} == decisions
        backup = Path(tmp) / "reviewed-backup"
        call("backup", backup)
        restored = json.loads(subprocess.check_output([exe, "sightings", backup, reference]))
        assert {r["id"]: r["decision"] for r in restored if r["decision"] != "candidate"} == decisions
        control = recordings["control"]
        call("withdraw", control["id"])
        assert not any(r["recording"] == control["id"] for r in call("sightings", reference))
        call("promote", control["id"])
        assert reviewed() == decisions
        call("forget", control["id"], control["sha"])
        assert set(reviewed().values()) == {"confirmed"}
        call("review-sighting", reference, tie_at_five("return")["id"], "candidate")
        assert not reviewed() and not call("sighting-references")


if __name__ == "__main__":
    main(*sys.argv[1:])
