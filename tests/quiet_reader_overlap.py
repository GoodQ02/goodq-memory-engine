"""Reproduce the public 10 dB miss with EXE dev-clean.tar.gz NEW_DIRECTORY.

Modified excerpts from LibriSpeech by V. Panayotov, G. Chen, D. Povey and S. Khudanpur
(CC BY 4.0, https://www.openslr.org/12/). Requires FFmpeg, NumPy and configured workers.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import wave

import numpy as np


MIX_SHA = "6205f314ee81229fa42903a6b29989e1e6bd48baefc482deac1c64ab1087cddb"
# Frozen source utterances, sample offsets and sample counts at 16 kHz.
PASSAGES = {
    "5694-64025-0001": (0, 64000), "7850-111771-0000": (15360, 64000),
    "5694-64025-0000": (9600, 5920), "7850-111771-0001": (84160, 5920),
}


def make_mix(archive, path):
    passages = {}
    with tarfile.open(archive, "r|*") as corpus:
        for entry in corpus:
            member = Path(entry.name)
            if member.suffix != ".flac" or member.stem not in PASSAGES:
                continue
            start, length = PASSAGES[member.stem]
            decoded = subprocess.check_output(
                ["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000",
                 "-f", "f32le", "pipe:1"], input=corpus.extractfile(entry).read())
            samples = np.frombuffer(decoded, "<f4")[start:start + length].astype("float64")
            passages[member.stem] = samples * .035 / np.sqrt(np.mean(samples ** 2))
    anchor_a, anchor_b, a, b = (passages[key] for key in PASSAGES)
    chunks = [np.zeros(6400)]
    gain = 10 ** (-10 / 20)
    for passage in (anchor_a, anchor_b, a, b + gain*a, b, a + gain*b):
        chunks.extend([passage, np.zeros(14400)])
    with wave.open(str(path), "wb") as pcm:
        pcm.setparams((1, 2, 16000, 0, "NONE", ""))
        pcm.writeframes(np.rint(np.concatenate(chunks)*32768).astype("<i2").tobytes())
    assert hashlib.sha256(path.read_bytes()).hexdigest() == MIX_SHA


def check_saved(exe, library):
    def cli(action, *args):
        return json.loads(subprocess.check_output([exe, action, library, *args]))

    rec, = [r for r in cli("recordings") if r["sha"] == MIX_SHA]
    turns = [t for t in cli("timeline", rec["id"]) if t["kind"] == "speaker_turn"]

    def overlap(t, a, b):
        return max(0, min(b, t["end"]) - max(a, t["start"]))

    readers = []
    for start in (.4, 5.3):
        durations = {}
        for turn in turns:
            label = turn["text"]
            durations[label] = durations.get(label, 0) + overlap(turn, start, start + 4)
        labels = {label for label, seconds in durations.items() if seconds > 2}
        assert len(labels) == 1, "missing or ambiguous solo anchor"
        readers.append(labels.pop())
    assert readers[0] != readers[1]
    for name in readers:
        covered_to = 14.01
        for turn in sorted((t for t in turns if t["text"] == name), key=lambda t: t["start"]):
            if turn["start"] <= covered_to:
                covered_to = max(covered_to, turn["end"])
        assert covered_to >= 14.38, f"{name} missing from the 370 ms overlap"
    for start, expected in [(10.2, readers[0]), (12.74, readers[1])]:
        assert {t["text"] for t in turns if overlap(t, start, start + .37) > 1e-7} == {expected}
    for a, b in [(0, .4), (4.4, 5.3), (9.3, 10.2), (10.57, 11.47),
                 (11.84, 12.74), (13.11, 14.01), (14.38, 15.28)]:
        assert not any(overlap(t, a, b) > 1e-7 for t in turns), "voice during digital silence"


if __name__ == "__main__":
    exe, archive, directory = (Path(a).resolve() for a in sys.argv[1:])
    directory.mkdir()
    wav, library = directory / "readers.wav", directory / "library"
    make_mix(archive, wav)
    job = json.loads(subprocess.check_output([exe, "ingest", library, wav]))
    subprocess.run([exe, "promote", library, job["id"]], check=True, stdout=subprocess.DEVNULL)
    check_saved(exe, library)
