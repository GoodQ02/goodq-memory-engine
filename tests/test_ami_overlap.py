import unittest

from ami_comparison import compare


class AmiOverlap(unittest.TestCase):
    def test_uses_global_ids_and_scores_only_the_joint_interval(self):
        # Clean solo passages establish labels 1, 2 and 3 for A, B and C.
        ref = [("A", 0, 4), ("B", 4, 4), ("C", 8, 4), ("A", 12, 1), ("B", 12, 1)]
        rttm = "\n".join(f"SPEAKER clip 1 {a} {d} <NA> <NA> {s} <NA> <NA>" for s,a,d in ref)
        segments = [(1,0,4), (2,4,8), (3,8,12), (1,12,13), (3,12,12.5),
                    (2,12.5,13), (3,12.75,13.5), (1,13,13.5)]
        rows = [dict(speaker=s, start=a, end=b) for s,a,b in segments]
        result = compare(rttm, rows, window=(12.25,13))["overlap_window"]
        self.assertEqual(result["reference_overlap_seconds"], .75)
        self.assertEqual(result["all_reference_speakers_seconds"], .5)
        self.assertEqual(result["exact_speaker_set_seconds"], .25)
        self.assertEqual(result["whole_clip_false_overlap_seconds"], .5)
