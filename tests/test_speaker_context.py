import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from staging import verify_context_audio


class SpeakerContext(unittest.TestCase):
    def test_verifies_the_entire_excerpt_at_the_requested_sample(self):
        def write(path, samples):
            with wave.open(str(path), "wb") as out:
                out.setparams((1, 2, 16000, 0, "NONE", ""))
                out.writeframes(samples)

        with tempfile.TemporaryDirectory() as folder:
            clip, context = (Path(folder) / name for name in ("clip.wav", "original.wav"))
            audio = struct.pack("<h", 321) * 70000
            write(clip, audio)
            write(context, bytes(32) + audio)
            self.assertEqual(verify_context_audio(clip, context, 1), 70016 / 16000)
            for offset in (0, 2):
                with self.assertRaises(ValueError):
                    verify_context_audio(clip, context, offset)
            write(context, bytes(32) + audio[:-2] + bytes(2))
            with self.assertRaisesRegex(ValueError, "does not match"):
                verify_context_audio(clip, context, 1)
