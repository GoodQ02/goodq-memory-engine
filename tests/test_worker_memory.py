import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import staging


class WorkerMemoryTests(unittest.TestCase):
    def worker(self, diagnostic, code):
        child = "import sys; sys.stderr.write(sys.argv[1]); sys.exit(int(sys.argv[2]))"
        staging.run_worker(sys.executable, "-c", child, diagnostic, str(code))

    def test_diagnostics_need_a_matching_message_and_a_failed_exit(self):
        diagnostic = "GGML_ASSERT(ctx->mem_buffer != NULL) failed"
        with mock.patch.object(sys, "stderr", io.TextIOWrapper(io.BytesIO())) as log:
            self.worker(diagnostic, 0)
            with self.assertRaises(subprocess.CalledProcessError):
                self.worker("other GGML assertion", 1)
            with self.assertRaises(staging.WorkerMemoryError):
                self.worker("x" * 8186 + diagnostic, 1)
            self.assertIn(diagnostic.encode(), log.buffer.getvalue())

    def test_ingest_checkpoints_allocation_failure_then_resumes_same_job(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "library"
            source = Path(temp) / "clip.wav"
            with wave.open(str(source), "wb") as audio:
                audio.setparams((1, 2, 16000, 0, "NONE", ""))
                audio.writeframes(bytes(3200))

            def media_command(program, *args):
                if program == "ffprobe":
                    return json.dumps({"format": {"format_name": "wav"},
                                       "streams": [{"index": 0, "codec_type": "audio"}]}).encode()
                self.assertEqual(program, "ffmpeg")
                shutil.copyfile(source, args[-1])

            def fail(*args):
                self.worker("mkl_malloc: failed to allocate memory", 1)

            with mock.patch.dict(os.environ, GOODQ_PROFILE="core"), \
                 mock.patch.object(staging, "execute", side_effect=media_command), \
                 mock.patch.object(sys, "stderr", io.TextIOWrapper(io.BytesIO())):
                with mock.patch.object(staging, "inference", side_effect=fail):
                    with self.assertRaises(staging.WorkerMemoryError):
                        staging.ingest(sys.executable, root, source)
                state, = root.glob("jobs/*/job.json")
                failed = staging.load(state)
                self.assertEqual((failed["status"], failed["active"], failed["failure_kind"]),
                                 ("failed", "speech", "worker_memory"))
                self.assertFalse((state.parent / "speech.json").exists())
                media = state.parent / "media.json"
                timestamp = media.stat().st_mtime_ns
                with mock.patch.object(staging, "inference",
                                       side_effect=lambda k, w, out: staging.atomic_json(out, {"segments": []})):
                    complete = staging.ingest(sys.executable, root, source)
                self.assertEqual((complete["id"], complete["run"], complete["status"]),
                                 (failed["id"], failed["run"], "staged"))
                self.assertEqual(media.stat().st_mtime_ns, timestamp)
                self.assertEqual(complete["stages"]["media"], failed["stages"]["media"])
                self.assertNotIn("failure_kind", complete)
                self.assertNotIn("error", complete)
