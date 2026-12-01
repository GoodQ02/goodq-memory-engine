# Public fixture evidence

These measurements describe runs on a Windows workstation with a GeForce RTX 4070 Ti SUPER and 16 GiB of GPU memory. The fixtures are obtained separately from the application. These are individual fixture trials. The six-file comparison with dev used a separate run. [Feature parity and head-to-head measurements](PARITY.md)

## Ingestion and retrieval

| Fixture and independent reference | Result |
| --- | --- |
| Original eight-second test movie with synthetic speech, a blank opening and a timed ORBIT overlay | CLI found speech and OCR. Exact-frame pixel comparison and blank-frame checks passed after reopening. A failed vision worker resumed using the existing OCR database. A reviewed correction survived reindex, withdrawal, republication and backup to a new library. |
| *Tears of Steel*, 734 seconds, including credits, downscaled to 720 pixels wide | The packaged application completed eleven stages and promoted 1,602 observations, including 146 scenes, 199 sampled frames, 529 OCR regions, 43 speech segments, 51 speaker turns and 32 object tracks. Ingest and promotion took 437 seconds. Repeating the same ingest took 0.24 seconds and reused its checksummed stages. The strongest result for “two people on a bridge” opened at 00:30. |
| Film dialogue compared with the published English subtitles | The default medium recognizer with VAD matched 228 of 335 reference word occurrences within one second of the cue. Large-v3 matched 224. Continuous medium transcription matched 297 but repeated a line four times during credits. Subtitles can edit spoken dialogue. The comparison counts nearby words and does not measure verbatim transcription accuracy. |
| AMI EN2002d, 60 seconds with overlapping speakers, manual words and reference turns | Native CPU diarization detected three of four speakers. With overlap included and no scoring collar, the error rate was 25.13% over 46.55 annotated speaker-seconds. Missed speech accounted for 6.18 seconds, false alarms 4.28 and speaker confusion 1.24. Medium ASR produced 45 sequence edits against 153 normalized manual words ordered by utterance start. Overlapping voices make that ordering approximate. |
| Same AMI excerpt with deterministic white noise added at 5 dB SNR | Medium ASR made 90 sequence edits against the same 153 words. An FFmpeg adaptive denoising trial made 95. Native Nemotron 3.5 ASR made 37 edits on the original and 112 on the noisy copy. Medium with VAD remains the default. Recreate the controlled mix with `tests/noisy_meeting.py mix`. |
| Two White House recordings from March and November 2009, five seconds each starting at 00:30 | The strongest cross-recording presenter match had cosine similarity 0.844. The strongest of three unrelated film-face candidates scored 0.098. One reviewed person reopened with an appearance in each address. The sample is too small to estimate a population error rate or set an automatic identity threshold. |

The film and subtitle scores can be reproduced with `tests/subtitle_comparison.py`. For speaker turns run `python tests/ami_comparison.py REFERENCE.rttm JOB/speakers.json`. User recordings are excluded from public qualification.

## Cross-recording tracking and identity

Two sampled frames from the March address also show the same presenter, necktie and chair. The pipeline linked all three across 4.97 seconds. A fourth track mislabeled part of a flag as a tie. The object and track IDs preserve that error for inspection.

Cross-recording object review used separate eight-second clips starting at 00:30 and 01:05 in the March 14 address. The control was a visually different tie at 00:30 in the November 28 address. Starting from the March reference tie, the striped tie in the second clip ranked first among nine candidate observations. The same ranking was observed with newly indexed crops and with saved pixels from the previous rebuild. A reviewer confirmed one March observation and rejected one November observation. After restarting the reader, Chrome played both reviewed moments within one source frame of the selected sample. The detector also returned flag boxes labeled as ties. Candidate rank is not an identity decision. Run `tests/sightings.py EXE LIBRARY` and `tests/sightings_reader.py EXE LIBRARY` on the three clips named in the test. Both tests use disposable library backups.

Two fourteen-second audio excerpts from the same White House addresses independently exercised voice matching. The reviewed presenter exemplar from the other recording scored 0.751. The largest similarity among three unrelated AMI speaker exemplars was 0.240. Both reviewed voice links reopened.

## Reviewed dates and saved views

The original CC0 filming-date fixture is generated offline by `tests/filming_date_fixture.py`. Its speech says June 12, 1994 and its overlay shows June 18, 1994. After an owner saved June 1994 and restarted the reader, both original observations reopened and the filing contained no day. The speech segment began at 0.85 seconds and the saved overlay frame at 10.00 seconds matched a separate decode by display ordinal. `tests/filming_month.py` checks catalog persistence and `tests/filming_month_reader.py` exercises saving, clearing, restarting and playing both citations.

The library-wide reviewed-month test uses four original CC0 recordings. In the reader, a June 1994 search initially returned one reviewed recording. After saving the view and closing the application, a second June recording received a month-only decision. Reopening the saved view returned both recordings. A reviewed July recording and an unreviewed recording mentioning June stayed out. All four citation buttons played their respective sources and both overlay frames matched independent decodes. The reviewed days remained unset. `tests/month_view_fixtures.py` extends the original reviewed June fixture and `tests/month_view_reader.py` exercises the saved view.

For the person filter, two constructed recordings share the same synthetic June 1994 review and conflicting days. One contains a silent archival insert from the public-domain March 14, 2009 White House address. The other only names Barack Obama in synthetic speech. After assigning the reviewed face in the insert, saving the person filter and restarting the reader, the appearance opened at 5 seconds. Its saved frame matched a separate decode. The filtered result also retained the two date citations and month-only precision. `tests/person_month_fixtures.py` and `tests/person_month_reader.py` reproduce this case.

The packaged reader at `d4f643aa` repeated the person-filter test in a disposable backup. Four June recordings appeared before filtering and one remained afterward. On reopening, the browser played the appearance at 5.04 seconds, speech at 0.88 and overlay at 10.04. The stored day remained unset. The test creates the identity assignment through the CLI before opening the reader.

## Installation and library recovery

A fresh Windows CPU worker installation also ingested the generated movie with the host interpreters and FFmpeg absent from PATH. A networking-disabled Windows Sandbox blocked the unsigned application under Device Guard, including after copying into Program Files.

Exact logical removal was tested against a restored disposable library using the source SHA and recording ID. It removed its catalog entries and job artifacts while preserving the independent original library and source movie.

## Fixture sources and attribution

- *Tears of Steel*, Blender Foundation and Blender Institute, CC BY 3.0. The downscaled copy retained the credits. [Project and license](https://mango.blender.org/about/) · [Source video and subtitles](https://media.xiph.org/tearsofsteel/)
- AMI Meeting Corpus, EN2002d excerpt and manual words, CC BY 4.0. Reference RTTM from BUT Speech@FIT AMI-diarization-setup, Apache-2.0. [Excerpt, references and attribution](https://github.com/NVIDIA/NeMo-Speech.cpp/tree/v0.3.0/test_files/diar)
- White House weekly addresses, Executive Office of the President, U.S. public domain. [March 14 recording](https://commons.wikimedia.org/wiki/File:2009-03-14_President_Obama%27s_Weekly_Address.ogv) · [November 28 recording](https://commons.wikimedia.org/wiki/File:2009-11-28_President_Obama%27s_Weekly_Address.ogv)

## Open release gates

Additional qualification covers speech under music, missed short speakers, independently labeled scene/event and object-track accuracy, equal-output cold and warm performance, migration of reviewed legacy libraries and a clean install on a second disconnected Windows host. [Scope and acceptance tests](PARITY.md)
