"""CLI bridge for the staged library; the Rust executable embeds these modules."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from staging import ingest
import catalog
import sightings
import filming_dates
import sequence
import history
from snapshot import backup
from reader import serve


def main():
    exe, action, path, *args = sys.argv[1:]
    root = Path(path).resolve()
    if action == "ingest":
        return ingest(exe,root,*args)
    if action == "serve-review":
        return serve(root,*args,review_enabled=True)
    commands = {"promote":catalog.promote,"find":catalog.find,"timeline":catalog.timeline,
                "recordings":catalog.recordings,"correct":catalog.correct,"reindex":catalog.reindex,
                "relink":catalog.relink,"similar":catalog.similar,"sounds":lambda r,q:catalog.similar(r,q,True),
                "serve":serve,"people":catalog.people,"person":catalog.person,"assign":catalog.assign,
                "appearances":catalog.appearances,"matches":catalog.matches,"export":catalog.export,
                "voice-suggestions":lambda r,key:catalog.matches(r,key,voice_suggestions=True),
                "withdraw":catalog.withdraw,"semantic":catalog.semantic,"ask":catalog.ask,
                "backup":backup,"related":catalog.related,"forget":catalog.forget,"event":catalog.event}
    commands.update({"sightings": sightings.candidates, "review-sighting": sightings.review,
                     "sighting-references": sightings.references})
    commands.update({"filming-dates": filming_dates.read, "review-month": filming_dates.review})
    commands.update({"find-month":filming_dates.search_month, "save-month-view":filming_dates.save_view,
                     "month-views":filming_dates.views, "open-month-view":filming_dates.open_view})
    commands.update({"sequence":sequence.compare, "history-options":history.options,
                     "history-compare":history.compare})
    return commands[action](root,*args)


if __name__ == "__main__":
    print(json.dumps(main(),ensure_ascii=True,allow_nan=False))
