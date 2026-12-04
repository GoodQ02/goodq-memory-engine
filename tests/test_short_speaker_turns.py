import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from staging import trim_digital_silence


class ShortSpeakerTurns(unittest.TestCase):
    def trim(self, samples, *turns):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "clip.wav"
            with wave.open(str(path), "wb") as pcm:
                pcm.setparams((1, 2, 16000, 0, "NONE", ""))
                pcm.writeframes(samples)
            return trim_digital_silence(list(turns), path)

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
