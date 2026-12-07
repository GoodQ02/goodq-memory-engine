"""Reproduce the IS1008a pause with EXE IS1008a.Array1-01.wav NEW_DIRECTORY.

The AMI Meeting Corpus recording is distributed under CC BY 4.0. Times in this
test are relative to the 45-second excerpt beginning at 155 s. The matched
copy adds four 370 ms words from the recording at known signal-to-noise ratios.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np


NATURAL = "21e5ef0fa7103ef7f23cbc1b66caa3fda1779b54d5afb7fc2ac6b828ee5a78f1"
INSERTED = "230a741481a73b3afa39fa978b4072a9bde1cab696baea9fe0a05c82cb07df98"


def make_fixtures(source, directory):
    rate = 16000
    with wave.open(str(source), "rb") as pcm:
        assert (pcm.getframerate(), pcm.getnchannels(), pcm.getsampwidth()) == (rate, 1, 2)
        pcm.setpos(155 * rate)
        natural = np.frombuffer(pcm.readframes(45 * rate), "<i2").astype(float)
    inserted = natural.copy()
    length = 5920
    ramp = np.linspace(0, 1, 80)
    for start, donor, snr in [(16.005, 17.54, -6), (18.29, 14.24, 0),
                              (39.54, 17.54, 0), (43.845, 14.24, -6)]:
        a, d = round(start * rate), round(donor * rate)
        word = natural[d:d + length].copy()
        word[:80] *= ramp
        word[-80:] *= ramp[::-1]
        bed = natural[a:a + length]
        gain = np.sqrt(np.mean(bed ** 2) / np.mean(word ** 2)) * 10 ** (snr / 20)
        inserted[a:a + length] += word * gain

    files = []
    for name, audio, expected in [("natural", natural, NATURAL), ("inserted", inserted, INSERTED)]:
        path = directory / f"IS1008a-{name}.wav"
        with wave.open(str(path), "wb") as pcm:
            pcm.setparams((1, 2, rate, 0, "NONE", ""))
            pcm.writeframes(np.rint(audio).astype("<i2").tobytes())
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
        files.append(path)
    return files


def check_saved(exe, library):
    def cli(*args):
        return json.loads(subprocess.check_output([exe, args[0], library, *args[1:]]))

    recordings = {r["sha"]: r["id"] for r in cli("recordings")}
    for sha in (NATURAL, INSERTED):
        turns = [t for t in cli("timeline", recordings[sha]) if t["kind"] == "speaker_turn"]

        def solo(a, b):
            hits = [t for t in turns if t["start"] < b and a < t["end"]]
            assert len(hits) == 1 and hits[0]["start"] <= a and b <= hits[0]["end"], (a, b, hits)
            return hits[0]["text"]

        # Both original faint words belong to the same annotated speaker.
        anchor = solo(11.5, 11.8)
        assert solo(9.205, 9.575) == solo(13.515, 13.885) == anchor
        if sha == NATURAL:
            assert solo(17.65, 17.90) == solo(19.05, 19.35)
            assert not any(t["start"] < 18.86 - 1e-7 and t["end"] > 18.20 + 1e-7 for t in turns)
        else:
            # The baseline also assigns a second track here. Require the
            # correct speaker for the full word even if that error persists.
            assert any(t["text"] == anchor and t["start"] <= 18.29 and t["end"] >= 18.66
                       for t in turns)


if __name__ == "__main__":
    exe, source, directory = (Path(arg).resolve() for arg in sys.argv[1:])
    directory.mkdir()
    library = directory / "library"
    for path in make_fixtures(source, directory):
        job = json.loads(subprocess.check_output([exe, "ingest", library, path]))
        assert job["status"] == "staged" and not job["reused"]
        subprocess.run([exe, "promote", library, job["id"]], stdout=subprocess.DEVNULL, check=True)
    check_saved(exe, library)
    print("Confirmed the pause center, adjacent speech, two faint solos and the matched insertion.")

