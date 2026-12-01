"""Prepare three additional CC0 recordings beside the original reviewed June fixture."""
import json
from pathlib import Path
import subprocess
import sys

from filming_date_fixture import generate


def prepare(exe, reviewed_library, destination):
    destination.mkdir()
    library = destination / "library"
    def call(action, *args):
        return json.loads(subprocess.check_output([exe, action, library, *args]))
    subprocess.run([exe,"backup",reviewed_library,library],check=True,stdout=subprocess.DEVNULL)
    for name, spoken, overlay, color in [
        ("July picnic", "July twelfth", "JULY 18, 1994", "0x30121a"),
        ("June station", "June fifth", "JUNE 09, 1994", "0x163322"),
        ("Unreviewed June", "June third", "JUNE 07, 1994", "0x242031"),
    ]:
        path = destination / (name + ".mp4")
        generate(path, narration=f"Today is {spoken} nineteen ninety four. This is our recording.",
                 overlay=overlay, color=color)
        key = call("ingest", path)["id"]
        call("promote", key)
        candidates = call("filming-dates", key)["candidates"]
        speech = next(r for r in candidates if r["kind"]=="speech")
        screen = next(r for r in candidates if r["kind"]=="ocr")
        if name=="July picnic":
            call("review-month",key,speech["id"],speech["dates"][0],screen["id"],screen["dates"][0])
        print(name,speech["text"],screen["text"],flush=True)


if __name__=="__main__":
    prepare(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]))
