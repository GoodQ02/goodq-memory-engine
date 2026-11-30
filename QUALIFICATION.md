# Public fixture evidence

These measurements describe runs on a Windows workstation with a GeForce RTX 4070 Ti SUPER and 16 GiB of GPU memory. The fixtures are obtained separately from the application.

| Fixture and independent reference | Result |
| --- | --- |
| Original eight-second test movie with synthetic speech, a blank opening and a timed ORBIT overlay | CLI found speech and OCR. Exact-frame pixel comparison and blank-frame checks passed after reopening. A failed vision worker resumed using the existing OCR database. A reviewed correction survived reindex, withdrawal, republication and backup to a new library. |
| *Tears of Steel*, 734 seconds, including credits, downscaled to 720 pixels wide | The packaged application completed eleven stages and promoted 1,602 observations, including 146 scenes, 199 sampled frames, 529 OCR regions, 43 speech segments, 51 speaker turns and 32 object tracks. Ingest and promotion took 437 seconds. Repeating the same ingest took 0.24 seconds and reused its checksummed stages. The strongest result for “two people on a bridge” opened at 00:30. |
| Film dialogue compared with the published English subtitles | The default medium recognizer with VAD matched 228 of 335 reference word occurrences within one second of the cue. Large-v3 matched 224. Continuous medium transcription matched 297 but repeated a line four times during credits. Subtitles can edit spoken dialogue. The comparison counts nearby words and does not measure verbatim transcription accuracy. |
| AMI EN2002d, 60 seconds with overlapping speakers, manual words and reference turns | Native CPU diarization detected three of four speakers. With overlap included and no scoring collar, the error rate was 25.13% over 46.55 annotated speaker-seconds. Missed speech accounted for 6.18 seconds, false alarms 4.28 and speaker confusion 1.24. Medium ASR produced 45 sequence edits against 153 normalized manual words ordered by utterance start. Overlapping voices make that ordering approximate. |
| Same AMI excerpt with deterministic white noise added at 5 dB SNR | Medium ASR made 90 sequence edits against the same 153 words. An FFmpeg adaptive denoising trial made 95. Native Nemotron 3.5 ASR made 37 edits on the original and 112 on the noisy copy. Medium with VAD remains the default. Recreate the controlled mix with `tests/noisy_meeting.py mix`. |
| Two White House recordings from March and November 2009, five seconds each starting at 00:30 | The strongest cross-recording presenter match had cosine similarity 0.844. The strongest of three unrelated film-face candidates scored 0.098. One reviewed person reopened with an appearance in each address. The sample is too small to estimate a population error rate or set an automatic identity threshold. |

Two sampled frames from the March address also show the same presenter, necktie and chair. The pipeline linked all three across 4.97 seconds. A fourth track mislabeled part of a flag as a tie. The object and track IDs preserve that error for inspection.

The film and subtitle scores can be reproduced with `tests/subtitle_comparison.py`. For speaker turns run `python tests/ami_comparison.py REFERENCE.rttm JOB/speakers.json`. User recordings are excluded from public qualification.

## Fixture sources and attribution

Two fourteen-second audio excerpts from the same White House addresses independently exercised voice matching. The reviewed presenter exemplar from the other recording scored 0.751. The largest similarity among three unrelated AMI speaker exemplars was 0.240. Both reviewed voice links reopened. A fresh Windows CPU worker installation also ingested the generated movie with the host interpreters and FFmpeg absent from PATH. A networking-disabled Windows Sandbox blocked the unsigned application under Device Guard, including after copying into Program Files.

- *Tears of Steel*, Blender Foundation and Blender Institute, CC BY 3.0. The downscaled copy retained the credits. [Project and license](https://mango.blender.org/about/) · [Source video and subtitles](https://media.xiph.org/tearsofsteel/)
- AMI Meeting Corpus, EN2002d excerpt and manual words, CC BY 4.0. Reference RTTM from BUT Speech@FIT AMI-diarization-setup, Apache-2.0. [Excerpt, references and attribution](https://github.com/NVIDIA/NeMo-Speech.cpp/tree/v0.3.0/test_files/diar)
- White House weekly addresses, Executive Office of the President, U.S. public domain. [March 14 recording](https://commons.wikimedia.org/wiki/File:2009-03-14_President_Obama%27s_Weekly_Address.ogv) · [November 28 recording](https://commons.wikimedia.org/wiki/File:2009-11-28_President_Obama%27s_Weekly_Address.ogv)

## Open release gates

Speech under music, missed short speakers, independently labeled scene/event and object-track quality, full-feature cold and warm performance against the previous system, existing production-store migration and fresh installation on a second disconnected Windows host remain open. Exact logical removal was tested against a restored disposable library using the source SHA and recording ID. It removed its catalog entries and job artifacts while preserving the independent original library and source movie.
