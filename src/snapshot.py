"""Copy a consistent catalog and the immutable evidence it references."""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile

import catalog
from staging import checked_job


def backup(root, destination):
    destination = Path(destination).resolve()
    if destination == root or root in destination.parents or destination.exists():
        raise ValueError("choose a new directory outside the source library")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        copy = Path(tmp) / "library"
        copy.mkdir()
        with closing(catalog.connect(root)) as src, closing(sqlite3.connect(copy/"catalog.sqlite")) as dst:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("catalog integrity check failed")
            keys = [r[0] for r in dst.execute("SELECT id FROM recordings")]
        for key in keys:
            source, job = checked_job(root, key)
            folder = copy / "jobs" / key
            folder.mkdir(parents=True)
            for item in job["stages"].values():
                shutil.copyfile(source/item["file"], folder/item["file"])
            shutil.copyfile(source/"job.json", folder/"job.json")
            checked_job(copy, key)
        copy.rename(destination)
    return {"library":str(destination),"recordings":len(keys)}
