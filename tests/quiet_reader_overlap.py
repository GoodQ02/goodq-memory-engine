"""Reproduce the public 10 dB hit with EXE dev-clean.tar.gz NEW_DIRECTORY [--noise-floor].

Modified excerpts from LibriSpeech by V. Panayotov, G. Chen, D. Povey and S. Khudanpur
(CC BY 4.0, https://www.openslr.org/12/). Requires FFmpeg, NumPy and configured workers.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
import wave

import numpy as np


MIX_SHA = "6205f314ee81229fa42903a6b29989e1e6bd48baefc482deac1c64ab1087cddb"
NOISY_SHA = "d71637f97ce1eb4646c898502ca305c0b0bece8ac8e9f2e1efd6d2081d0b4eea"
# Frozen source utterances, sample offsets and sample counts at 16 kHz.
PASSAGES = {
    "5694-64025-0001": (0, 64000), "7850-111771-0000": (15360, 64000),
    "5694-64025-0000": (9600, 5920), "7850-111771-0001": (84160, 5920),
}


def make_mix(archive, path, noise_floor=False):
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
    samples = np.rint(np.concatenate(chunks)*32768)
    if noise_floor:
        rng = np.random.default_rng(20261205)
        samples = np.clip(np.rint(samples + rng.normal(0, 32.768, len(samples))), -32768, 32767)
    with wave.open(str(path), "wb") as pcm:
        pcm.setparams((1, 2, 16000, 0, "NONE", ""))
        pcm.writeframes(samples.astype("<i2").tobytes())
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (NOISY_SHA if noise_floor else MIX_SHA)


def check_saved(exe, library, noise_floor=False):
    def cli(action, *args):
        return json.loads(subprocess.check_output([exe, action, library, *args]))

    source_sha = NOISY_SHA if noise_floor else MIX_SHA
    rec, = [r for r in cli("recordings") if r["sha"] == source_sha]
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
    false_seconds = 0.0
    for a, b in [(0, .4), (4.4, 5.3), (9.3, 10.2), (10.57, 11.47),
                 (11.84, 12.74), (13.11, 14.01), (14.38, 15.28)]:
        cursor = a
        for t in sorted(turns, key=lambda t: t["start"]):
            start, end = max(cursor, t["start"]), min(b, t["end"])
            if start < end:
                false_seconds += end - start
                cursor = end
    limit = 1.45 if noise_floor else 0.0
    assert false_seconds <= limit + 1e-7, f"{false_seconds:.3f} s of false speech during pauses"
    return false_seconds


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("exe", "archive", "directory"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--noise-floor", action="store_true")
    args = parser.parse_args()
    exe, archive, directory = args.exe.resolve(), args.archive.resolve(), args.directory.resolve()
    directory.mkdir()
    wav, library = directory / "readers.wav", directory / "library"
    make_mix(archive, wav, args.noise_floor)
    job = json.loads(subprocess.check_output([exe, "ingest", library, wav]))
    subprocess.run([exe, "promote", library, job["id"]], check=True, stdout=subprocess.DEVNULL)
    seconds = check_saved(exe, library, args.noise_floor)
    print(f"Recovered the 370 ms overlap with {seconds:.3f} s of speech in 5.800 s of pauses.")
