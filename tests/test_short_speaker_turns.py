import math
import random
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from staging import trim_speaker_pauses


class ShortSpeakerTurns(unittest.TestCase):
    def trim(self, samples, *turns):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "clip.wav"
            with wave.open(str(path), "wb") as pcm:
                pcm.setparams((1, 2, 16000, 0, "NONE", ""))
                pcm.writeframes(samples)
            return trim_speaker_pauses(list(turns), path)

    def test_splits_both_tracks_only_at_sustained_digital_silence(self):
        quiet = b"\x01\x00" * 1600
        gap = bytes(2 * 1600)
        samples = gap + quiet + gap + quiet + gap
        turns = [{"speaker": i, "start": 0.0, "end": 0.5} for i in (1, 2)]
        expected = [{**turn, "start": start, "end": end}
                    for turn in turns for start, end in [(0.1, 0.2), (0.3, 0.4)]]
        self.assertEqual(self.trim(samples, *turns), expected)

    def test_keeps_brief_zero_crossings_and_partial_last_frame(self):
        samples = b"\x01\x00" * 160 + bytes(2 * 1120) + b"\xff\xff" * 11
        end = len(samples) / 32000
        turn = {"speaker": 2, "start": 0.004, "end": end}
        self.assertEqual(self.trim(samples, turn), [turn])

    def test_discards_predictions_entirely_inside_silence(self):
        turn = {"speaker": 1, "start": 0.02, "end": 0.08}
        self.assertEqual(self.trim(bytes(2 * 1601), turn), [])

    def test_trims_stationary_noise_but_keeps_a_tonal_signal_at_the_same_level(self):
        rng = random.Random(41)
        floor = [rng.choice((-32, 32)) for _ in range(8000)]
        tone = [round(45 * math.sin(i * math.tau / 100)) for i in range(8000)]
        loud = [s * 64 for s in tone]
        samples = loud + floor + tone + floor + loud
        turn = {"speaker": 2, "start": 0, "end": 2.5}
        for gain in (1, 8):
            with self.subTest(gain=gain):
                pcm = struct.pack(f"<{len(samples)}h", *(s * gain for s in samples))
                kept = self.trim(pcm, turn)
                self.assertTrue(any(t["start"] <= 1 and t["end"] >= 1.5 for t in kept))
                self.assertFalse(any(t["start"] < .9 and t["end"] > .6 for t in kept))
                self.assertFalse(any(t["start"] < 1.9 and t["end"] > 1.6 for t in kept))
