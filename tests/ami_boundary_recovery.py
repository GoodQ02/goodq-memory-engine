"""Check the regressed AMI interval and the 10 dB readers in a reopened library.

Run with EXE LIBRARY AMI_RTTM after ingesting and promoting the standalone AMI
excerpt and the public mixture constructed by quiet_reader_overlap.make_mix.
"""
import json
from pathlib import Path
import subprocess
import sys

from ami_comparison import compare
from quiet_reader_overlap import check_saved


AMI_SHA = "3799465f48f0cf14c9ec4cedd085b3f36d4893a1f48748c37e4eb4a893d617de"


def check_ami(exe, library, rttm):
    def cli(action, *args):
        return json.loads(subprocess.check_output([exe, action, library, *args]))

    rec, = [r for r in cli("recordings") if r["sha"] == AMI_SHA]
    job = json.loads((library / "jobs" / rec["id"] / "job.json").read_bytes())
    assert "speaker_context" not in job["policy"], "expected the standalone mono excerpt"
    turns = [{"speaker": row["text"], "start": row["start"], "end": row["end"]}
             for row in cli("timeline", rec["id"]) if row["kind"] == "speaker_turn"]
    result = compare(rttm.read_text(), turns, window=(2.641, 2.740))
    window = result["overlap_window"]
    assert abs(window["reference_overlap_seconds"] - .099) < 1e-6
    assert abs(window["exact_speaker_set_seconds"] - .099) < 1e-6, window
    # The historical count and identity metrics each dropped 99 ms at different times.
    later = compare(rttm.read_text(), turns, window=(2.891, 2.990))["overlap_window"]
    assert abs(later["all_reference_speakers_seconds"] - .099) < 1e-6, later
    return result


if __name__ == "__main__":
    exe, library, rttm = map(Path, sys.argv[1:])
    print(json.dumps(check_ami(exe, library, rttm), indent=2))
    check_saved(exe, library)
