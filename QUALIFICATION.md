# Public fixture evidence

These measurements describe runs on a Windows workstation with a GeForce RTX 4070 Ti SUPER and 16 GiB of GPU memory. The fixtures are obtained separately from the application. These are individual fixture trials. The six-file comparison with dev used a separate run. [Feature parity and head-to-head measurements](PARITY.md)

## Brief title recovery and full-film cost

On the generated 25 fps COPPER LANTERN card, text appears only on frames 58–65 (zero-based). Automatic ingest and promotion produced one OCR hit. A fresh browser opened and played frame 62 at 2.48 s. The saved image matched an independent source decode. All 242 blank frames returned zero OCR regions in a separate explicit-import control. The original sampler at `5973d30e` missed the title. Reproduce with `python tests/brief_overlay.py EXE` using the configured workers, Playwright and Chrome.

A same-machine rerun of the complete 734-second *Tears of Steel* film used separate empty libraries, the same offline workers and CUDA large-v3 supported speech. Each column is one run with preinstalled models.

| Single-film library | Original sampler | Change-triggered sampler |
| --- | ---: | ---: |
| Ingest and promotion | 413.24 s | 423.48 s |
| Retained library | 60.86 MiB | 61.31 MiB |
| Stored frames / OCR regions | 199 / 529 | 204 / 539 |

The 199 original timestamps, PNG digests and OCR results matched in both libraries. Five additional frames contributed ten OCR regions, including the opening credit “Blender Foundation Presents” at 2.833 s. The additional sampling qualifies near-still picture changes. Brief text over moving footage remains unqualified.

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

## Speech on the frozen comparison inputs

`tests/speech_path.py EXE FIXTURES REFERENCES NEW_OUTPUT` runs fresh ingestion and promotion, reopens the library and checks the published transcript, timed words and search hits. It verifies the hashes of the three frozen media files and both independent references. `tests/speech_music.py` generates the CC0 instrumental and mixes the same track under a known eight-word sentence. Configure the pinned large-v3 weights with `GOODQ_ASR_VARIANT=large_v3` and `GOODQ_DEVICE=cuda` to select the supported-speech gate.

| Measure | Earlier rebuild, medium | Dev baseline | Rebuild, large-v3 |
| --- | ---: | ---: | ---: |
| Clean AMI sequence edits, 153 reference words | 45 | 37 | 37 |
| +5 dB noisy AMI sequence edits, same reference | 97 | 81 | 77 |
| Film reference words within one second of subtitle cue | 224/335 | 263/335 | 271/335 |
| Noisy “plain text file” in the first five results | Miss | Miss | Hit at 0.52 s |

The music-only control yielded zero words. The same instrumental with narration yielded all eight scripted words and no extras. In the initial large-v3 trial, the three speech stages took 10.2 s, 10.9 s and 33.8 s for the clean meeting, noisy meeting and film respectively. The earlier medium stages took 5.9 s, 5.8 s and 11.1 s on the same machine. Each timing includes audio extraction and worker startup. Ingest through promotion for those five inputs totaled 10m 02s, with a sampled whole-device peak of 12.50 GiB on the 16 GiB card. That workload differs from the earlier six-file timing. The frozen inputs were used when choosing the processing settings. Independent recordings are needed to estimate generalization.

The initial sampled decoder returned 266/335 timed film words and then 252/335 on a fresh import. The supported-speech profile now uses beam decoding at zero temperature. A line inside a gap between detected voices can qualify within one 30-second model context if the decoder reports a no-speech probability below 0.2 and a mean log probability of at least −1. The timeline records the support for each segment. The film produced 51 segments overlapping detected voice and eight supported by the decoder between voices. The repeat check compares the published transcript, support labels and every word’s start and end times against a second decode of the same PCM audio.

## Cross-recording tracking and identity

Two sampled frames from the March address also show the same presenter, necktie and chair. The pipeline linked all three across 4.97 seconds. A fourth track mislabeled part of a flag as a tie. The object and track IDs preserve that error for inspection.

Cross-recording object review used separate eight-second clips starting at 00:30 and 01:05 in the March 14 address. The control was a visually different tie at 00:30 in the November 28 address. Starting from the March reference tie, the striped tie in the second clip ranked first among nine candidate observations. The same ranking was observed with newly indexed crops and with saved pixels from the previous rebuild. A reviewer confirmed one March observation and rejected one November observation. After restarting the reader, Chrome played both reviewed moments within one source frame of the selected sample. The detector also returned flag boxes labeled as ties. Candidate rank is not an identity decision. Run `tests/sightings.py EXE LIBRARY` and `tests/sightings_reader.py EXE LIBRARY` on the three clips named in the test. Both tests use disposable library backups.

Two fourteen-second audio excerpts from the same White House addresses independently exercised voice matching. The reviewed presenter exemplar from the other recording scored 0.751. The largest similarity among three unrelated AMI speaker exemplars was 0.240. Both reviewed voice links reopened.

## Reviewed dates and saved views

The original CC0 filming-date fixture is generated offline by `tests/filming_date_fixture.py`. Its speech says June 12, 1994 and its overlay shows June 18, 1994. After an owner saved June 1994 and restarted the reader, both original observations reopened and the filing contained no day. The speech segment began at 0.85 seconds and the saved overlay frame at 10.00 seconds matched a separate decode by display ordinal. `tests/filming_month.py` checks catalog persistence and `tests/filming_month_reader.py` exercises saving, clearing, restarting and playing both citations.

The library-wide reviewed-month test uses four original CC0 recordings. In the reader, a June 1994 search initially returned one reviewed recording. After saving the view and closing the application, a second June recording received a month-only decision. Reopening the saved view returned both recordings. A reviewed July recording and an unreviewed recording mentioning June stayed out. All four citation buttons played their respective sources and both overlay frames matched independent decodes. The reviewed days remained unset. `tests/month_view_fixtures.py` extends the original reviewed June fixture and `tests/month_view_reader.py` exercises the saved view.

For the person filter, two constructed recordings share the same synthetic June 1994 review and conflicting days. One contains a silent archival insert from the public-domain March 14, 2009 White House address. The other only names Barack Obama in synthetic speech. After assigning the reviewed face in the insert, saving the person filter and restarting the reader, the appearance opened at 5 seconds. Its saved frame matched a separate decode. The filtered result also retained the two date citations and month-only precision. `tests/person_month_fixtures.py` and `tests/person_month_reader.py` reproduce this case.

The initial packaged reader at `d4f643aa` required a CLI assignment. The current `tests/person_month_reader.py` starts with an unknown face and performs assignment, correction and undo in the browser. After restart, the saved view showed one of four June recordings, the five-entry history and the matching saved frame. Its three playback targets were 5.00, 0.85 and 10.00 seconds. A separately reviewed narrator reopened as voice evidence and yielded zero appearances in the June person search.

The public compilation made by `tests/interval_fixture.py` joins the archival June clip to a July segment that only speaks the name. The final package ingested it into an empty library with large-v3. In `tests/interval_reader.py`, the reviewer assigned the unknown face in the browser and filed each conflicting date pair against its own 14-second interval. The reopened person views returned one result for June and zero for July. Playback opened the appearance at 5.04 s, speech at 0.80 s and overlay at 10.04 s, and stopped at the June boundary. The disputed day stayed unset. The earlier medium speech fixture also passed with a spoken playback time of 0.88 s.

## Installation and library recovery

A fresh Windows CPU worker installation also ingested the generated movie with the host interpreters and FFmpeg absent from PATH. A networking-disabled Windows Sandbox blocked the unsigned application under Device Guard, including after copying into Program Files.

Exact logical removal was tested against a restored disposable library using the source SHA and recording ID. It removed its catalog entries and job artifacts while preserving the independent original library and source movie.

## Fixture sources and attribution

- *Tears of Steel*, Blender Foundation and Blender Institute, CC BY 3.0. The downscaled copy retained the credits. [Project and license](https://mango.blender.org/about/) · [Source video and subtitles](https://media.xiph.org/tearsofsteel/)
- AMI Meeting Corpus, EN2002d excerpt and manual words, CC BY 4.0. Reference RTTM from BUT Speech@FIT AMI-diarization-setup, Apache-2.0. [Excerpt, references and attribution](https://github.com/NVIDIA/NeMo-Speech.cpp/tree/v0.3.0/test_files/diar)
- White House weekly addresses, Executive Office of the President, U.S. public domain. [March 14 recording](https://commons.wikimedia.org/wiki/File:2009-03-14_President_Obama%27s_Weekly_Address.ogv) · [November 28 recording](https://commons.wikimedia.org/wiki/File:2009-11-28_President_Obama%27s_Weekly_Address.ogv)

## Source branch and worker distribution

The public development branch contains source, a Cargo lockfile, model fingerprints and fixture generators. The Windows reader and worker builders install SQLite 3.54.1 from a checksum-verified archive and check that the loaded library supports FTS5. The bundled Rust dependency also uses patched SQLite. [RustSec advisory](https://rustsec.org/advisories/RUSTSEC-2026-0459.html)

On December 1, 2026 the worker checks found zero OSV matches across the resolved 43-wheel vision stack and 73-wheel OCR stack. Every wheel matched its publisher's SHA-256. The offline builders enforce those hashes. Vision uses Torch 2.14.1+cu126, Transformers 5.25.0 and Pillow 13.0.0. OCR also uses Pillow 13.0.0. The earlier source-branch check covered all 50 Rust registry packages. Advisory results are specific to the packages, versions and date checked. [PyTorch CUDA wheels](https://download.pytorch.org/whl/cu126/torch/) and [OSV query API](https://google.github.io/osv.dev/api/)

The Windows executable imported the public two-month compilation with the new vision worker on CPU and CUDA. All seven captions matched the previous worker verbatim. All seven image vectors, three sound vectors and 13 shared distinct text embeddings scored above 0.99999 cosine similarity to their previous values. Fresh processes found the archival appearance and its caption at 5 seconds and returned the same three sound windows in the same order. The new worker also searched a backup of the previous library. To repeat the searches, promote the compilation from `tests/interval_fixture.py` in an otherwise empty library and run `python tests/vision_search.py GOODQ_EXE LIBRARY`. The two upgraded workers also passed a combined CUDA import. The offline OCR worker passed the generated ORBIT exact-frame and blank-frame controls before and after reopening.

The date and person browser checks observe the frame presented by the seek and then confirm that normal playback advances. This keeps browser scheduling after playback starts from obscuring the source timestamp.

## Cross-recording voice on GOOD-CUBE

The corpus contained seven 24-second clips. Each of three readers supplied two different books, and a fourth reader appeared once. All seven source hashes and six directed partner searches were frozen before ingestion. Dev `a1d5a91a` and the original rebuild `e3314935` used separate empty libraries. Inputs came from the [LibriSpeech ASR corpus](https://www.openslr.org/12/).

| Configuration | Correct partner first | Unpaired reader | Ingest and promotion | Library size |
|---|---:|---|---:|---:|
| Dev, retained scene samples | 6/6 | No match | 762.78 s | 282.44 MiB |
| Original rebuild, raw nearest voices | 5/6 | Wrong voice ranked first | 299.65 s | 2.46 MiB |
| Rebuild with portable verifier, reader suggestions | 6/6 | Zero suggestions | 240.84 s | 2.15 MiB |

Every paired result opened the correct recording and played audio in Chrome in two fresh reader processes. The test checked the served files against the frozen hashes. Raw and reviewed rankings remained separate from identity assignment. Five original speaker turns extended 10 ms beyond the clips; fresh turns stayed within their streams. The original captioner described a white border in all 42 spatially uniform frames. Fresh ingestion produced zero captions on those frames, retained their visual evidence and preserved all seven spoken transcripts and timestamps. The mixed archival scene still returned its caption and face within the known insert.

Costs are one serial run per arm on GOOD-CUBE with preinstalled models. Retained library sizes exclude the shared workers, fixtures and the 80.25 MiB verification model. Dev's first attempt lost the WSL audio worker and yielded no voice samples. The timed repeat recovered seven, with a degraded overall receipt and six pending vector payload deliveries after reconciliation. Its persisted graph combined the first two readers in one pattern. Its individual scene embeddings are the quality comparator in the table. A library created before the new verifier recovered four of the six partners as qualified reader suggestions without re-ingestion.

The speaker-worker checks used separate readers. With 17 calibration pairs, the ECAPA floor of 0.40 retained all 34 partners with no impostor above the floor. In eight reserved pairs, all 16 partners ranked first and two queries included an additional incorrect voice. In a separate 28-recording development corpus, all 24 partners ranked first, four unpaired readers had zero suggestions and three paired queries also returned a wrong lower-ranked voice. These are clean English audiobook results. Names still require review.

To reproduce the seven-scene test, run `python tests/voice_fixtures.py test-clean.tar.gz NEW_FOLDER`, ingest and promote the seven files in an empty library with both voice models configured, then run `python tests/voice_reader.py GOODQ_EXE LIBRARY NEW_FOLDER/plan.json`. The test covers the CLI, both reader modes, source hashes, seeks, advancing audio and the no-match control.

On the music-only control the packaged importer returned zero voices and no speech. The same music under the synthetic bicycle line yielded one voice and the line. The one-minute AMI meeting produced three of four annotated speakers and a 25.13% diarization error rate. Short or overlapping speakers remain a production gap. A deliberately invalid verifier file failed the speaker stage and prevented promotion. Restoring the qualified graph let the same job resume, produce a verified voice and promote successfully.

## AMI short-turn follow-up

The independent EN2002d reference attributes “Okay” (26.750–27.110 s) and “Are we done?” (28.370–28.740 s) to FEO072. The second interval overlaps FEO070 in the reference. The following scores include overlapping speech, use no collar and apply one speaker mapping across the entire 60-second recording.

| Input and run | Speakers | FEO072 coverage | DER | Miss / false alarm / confusion (speaker-seconds) | Speaker stage | Total ingest |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| Archived dev output, same excerpt | 2 | 0 / 0.730 s | 27.89% | 2.066 / 3.289 / 7.630 | Unmeasured | Unmeasured per clip |
| Previous rebuild, excerpt | 3 | 0 / 0.730 s | 25.13% | 6.180 / 4.281 / 1.236 | 13.27 s | 54.59 s |
| Full attention, excerpt | 3 | 0 / 0.730 s | 23.56% | 4.810 / 4.539 / 1.616 | 2.41 s | 44.67 s |
| Excerpt with three minutes of preceding mono audio | 4 | 0.730 / 0.730 s | 24.70% | 5.672 / 4.221 / 1.603 | 56.61 s | 98.28 s |

Each rebuild timing comes from one serial ingest into a separate empty library on the reference workstation. The archived dev score uses its saved scene starting at zero, verified against the same source hash. The context-assisted result attributed 1.566 seconds to the fourth speaker in two turns. Of this, 0.836 seconds lay outside the reference turns. It omitted FEO070 throughout the 0.370-second annotated overlap. The fourth speaker had too little exclusive speech for a cross-recording voice exemplar. The isolated excerpt recovered MEE073's 14.680–14.880 s turn using full attention.

To reproduce the context check, extract samples 31,240,000 through 35,080,000 (end exclusive) from the 16 kHz EN2002d headset mix as mono PCM16 WAV. Ingest the frozen AMI video excerpt with `--speaker-context CONTEXT.wav 180000`, promote it, then run `python tests/ami_context_reader.py GOODQ_EXE LIBRARY AMI_RTTM`. The check reopens both reader modes, verifies the source digest and checks that audio decodes across both reference intervals. The RTTM is used only by the scorer. [AMI corpus and recordings](https://groups.inf.ed.ac.uk/ami/download/)

The seven public reader clips again returned six correct partners and zero suggestions for the unpaired reader in both reader modes. Speaker processing summed to 11.38 seconds, down from 29.99 in the previous qualification. Total ingest summed to 264.32 seconds, up from 236.32 in that earlier run. On fresh music controls, the instrumental produced zero turns, voices and transcript segments. Speech under the same music produced one voice and the bicycle sentence. Together those two ingests took 43.73 seconds. A context offset one second early failed the speaker stage and blocked promotion.

### Clip-only overlap at 28.370–28.740 s

Neither the default nor an experimental two-speaker separator recovered both annotated speakers in this interval from the mono clip. With the separator, the two estimated signals were diarized together and projected onto the original source clock. After reopening, both readers played the original clip through the interval, showing one anonymous turn mapped to FEO070.

| Whole 60-second excerpt | Default | SepFormer trial |
| --- | ---: | ---: |
| Jointly correct time out of 0.370 s | 0 s | 0 s |
| DER, no collar, overlap included | 23.56% | 40.26% |
| Miss / false alarm / confusion (speaker-seconds) | 4.810 / 4.539 / 1.616 | 10.133 / 2.397 / 6.212 |
| Any two detected voices during 2.400 s of annotated overlap | 1.189 s | 0 s |
| False overlap elsewhere in the clip | 1.159 s | 0 s |
| Speaker stage / full ingest, one serial run in seconds | 2.39 / 44.53 | 7.13 / 51.08 |

The manual word annotations place FEO070’s “Yeah” across FEO072’s “Are we done?”. FEO072’s individual headset was 24.65 dB louder in this interval. The headsets were used only for diagnosis. Score the published reference with `python tests/ami_comparison.py AMI.rttm speakers.json --overlap 28.370 28.740`. The overlap check uses speaker identities mapped across the whole clip. Full speaker-set agreement and false overlap expose errors that a speaker count alone can hide. [AMI manual annotations](https://groups.inf.ed.ac.uk/ami/download/)

On a separate public control we mixed two LibriSpeech readers for 370 ms and used their solo passages to identify the tracks. The default recovered both voices for all 370 ms at equal levels. When the second voice was 25 dB quieter it recovered zero jointly correct time. The separation trial missed the pair at both levels. Both arms returned six correct cross-recording partners with zero extra hits in each reopened reader mode. The unpaired reader returned zero suggestions. Instrumental music yielded zero turns, voices and transcript segments, while the speech-under-music control retained one voice and the bicycle sentence.

### Quieter-reader overlap by level

On GOOD-CUBE at `0db8a580`, six held-out LibriSpeech dev-clean reader pairs supplied twelve 370 ms overlaps with the quieter role reversed. Each recording supplied its own four-second solo passages for mapping the anonymous tracks. The same passages were mixed at every integer RMS gap from 0 to 25 dB. Both mapped readers had to be active at the same instant for that time to count. [LibriSpeech, CC BY 4.0](https://www.openslr.org/12/)

| Gap | Correct overlap time | Full / partial / missed out of 12 |
| ---: | ---: | ---: |
| 0 dB | 100.0% | 12 / 0 / 0 |
| 5 dB | 100.0% | 12 / 0 / 0 |
| 10 dB | 91.7% | 11 / 0 / 1 |
| 15 dB | 57.6% | 5 / 2 / 5 |
| 16 dB | 49.1% | 5 / 1 / 6 |
| 20 dB | 24.5% | 2 / 1 / 9 |
| 25 dB | 15.3% | 1 / 1 / 10 |

All twelve passages retained both speakers through 9 dB. At 10 dB reader 7850 dropped out under reader 5694. At 25 dB reader 2412 retained 370 ms under reader 3752, and reader 8842 retained 309 ms under reader 6313. The ten other directions missed. These thresholds describe six pairs of short read-speech excerpts.

The speaker-stage sweep covered 156 mixes. Full ingestion and promotion covered all 42 recordings at the seven tabled levels in a new library. Both reopened browser modes played all 84 source intervals, including all 53 with joint hits. No extra or wrong voice appeared on the 84 matched solo probes. Across the full recordings, 80.780 of 243.600 seconds of inserted silence carried a voice, including 16.069 seconds marked as overlapping speech.

Median full ingest was 19.70 s per 15.28 s recording, including 1.20 s for speakers. The library retained 8,032,013 bytes, excluding fixtures and installed workers and models.

### Recovering the first 10 dB miss

At `eeeecb5d`, the short-input diarizer used an onset threshold of 0.55, a 240 ms minimum turn and 120 ms padding on each end. Padded turns exclude runs of at least 80 ms of digital zeros measured in 10 ms PCM frames. Long-input streaming keeps its previous settings. No additional model inference is required.

Reader 7850 under reader 5694 recovered all 370 ms at 14.010–14.380 s, up from zero. Both reopened readers played the original through the interval with both speaker IDs. Across all 312 direction-by-gap comparisons, 27 recovered additional time and 285 were unchanged. The first partial loss moved to 11 dB and the first complete miss to 12 dB. Aggregate coverage first fell below half at 19 dB, previously 16 dB. This comparison uses the same passages as the baseline, including the pair used to select the settings.

| RMS gap | Baseline correct overlap | Updated correct overlap |
| ---: | ---: | ---: |
| 0 dB | 100.0% | 100.0% |
| 10 dB | 91.7% | 100.0% |
| 15 dB | 57.6% | 71.8% |
| 16 dB | 49.1% | 58.3% |
| 18 dB | 33.3% | 55.6% |
| 19 dB | 33.3% | 33.3% |
| 20 dB | 24.5% | 33.3% |
| 25 dB | 15.3% | 16.2% |

The full 1 dB sweep used 156 recordings at the speaker stage. At seven levels, 42 fresh application ingests reproduced the expected turns. Both browser modes played all 84 target intervals, with 58 jointly recovered hits per mode, previously 53. Speech in the 243.600 s of digital silence fell from 80.780 s to zero, including 16.069 s of former false overlap. Both versions had zero false second voices on the 84 matched solo probes. On a separate 10 dB mix with a −60 dBFS noise floor, both recovered the full target. Speech in the 5.800 s of noise-only intervals fell from 1.780 s to 1.450 s.

Median full ingest was 25.80 s versus 19.70 s in the historical baseline. The speaker stage took 1.23 s versus 1.20 s. In a separate same-session four-file comparison with arm order alternated, median full ingest was 25.88 s versus 25.98 s. The two full libraries retained 7.70 and 7.66 MiB respectively, excluding input media and installed assets.

The 60 s AMI control's overlap-inclusive DER moved from 23.56% to 22.90%. Any two predicted speakers within its 2.400 s of annotated overlap covered 1.090 s, previously 1.189 s. Both versions missed the documented 370 ms AMI overlap. Both reopened modes retained all six cross-recording partners with zero extras. Instrumental music produced no speech or speaker evidence and speech under music retained one speaker.

Reproduce the first miss regression with `python tests/quiet_reader_overlap.py EXE dev-clean.tar.gz NEW_DIRECTORY` and the configured offline workers. The test reconstructs the frozen public mix, ingests it, promotes it, and checks both mapped speakers and the solo and silence controls through fresh timeline reads. [LibriSpeech dev-clean, CC BY 4.0](https://www.openslr.org/12/)

### AMI overlap boundaries after quiet-reader recovery

The 99 ms loss reported at `eeeecb5d` occurred at 2.641–2.740 s of the standalone 60 s AMI excerpt. The older second track mapped to MEE073, whose annotated turn began at 2.860 s. The updated output covers all 99 ms with the annotated pair, FEO070 and MEE071. A separate identity-aware loss of the same duration occurred at 2.891–2.990 s. Both annotated speakers, MEE071 and MEE073, returned there, along with an extra FEO070 tail. The reference mapping uses the full excerpt. No headsets, reference labels or extra context enter inference.

The short-input offline profile permits up to one second of inactivity within a speaker turn and uses 0.45 onset, 60 ms start padding and 120 ms end padding. This reduces missed speaker time at the cost of extending some turns into pauses.

| Standalone AMI metric | `eeeecb5d` | Updated |
| --- | ---: | ---: |
| DER, zero collar with overlap | 22.90% | 17.31% |
| Miss / false alarm / confusion in speaker-seconds | 5.310 / 4.000 / 1.350 | 2.050 / 5.320 / 0.690 |
| All reference speakers present during 2.400 s of overlap | 0.840 s | 1.600 s |
| False overlap elsewhere | 1.040 s | 1.030 s |
| Any voice during annotated silence | 2.950 s | 4.110 s |

Both reopened browser modes played the AMI boundaries and all 370 ms of reader 7850 under 5694 at 10 dB. The complete six-pair reader sweep from 0–25 dB recovered 83.550 s versus 81.030 s of 115.440 s of known overlap. Of 312 directed measurements 15 improved and 0 lost time. Both arms had zero extra or wrong speakers on the 312 matched solo probes and zero speech in 904.8 s of inserted digital silence. The 42 full ingests matched the native grid. Each reopened browser mode played all 84 corresponding intervals. The AMI fourth speaker at 28.370–28.740 s remains missed on the clip alone.

On the three immediately preceding non-overlapping AMI minutes, pooled DER fell from 21.09% to 11.70%, while false overlap rose from 3.840 to 4.870 s. On 12 abrupt A–B–A reader switches, an extra voice covered 4.150 then 4.440 s of 4.440 s of solo responses. These controls measure premature starts and late stops in continuous audio.

On the 10 dB reader mix with a −60 dBFS noise floor, both builds recovered the full target. Any speech in 5.800 s of noise-only gaps increased from 1.450 s to 3.160 s, while false overlap fell from 0.470 to 0.410 s.

Median full ingest was 25.80 s previously and 17.90 s now. The speaker stage took 1.234 and 1.109 s respectively. A separate same-session comparison alternated arm order on four files, including the target meeting. Median ingest was 19.245 and 19.165 s. The two 42-record libraries retained 7.70 and 7.72 MiB, excluding sources and installed assets.

Each reopened browser mode played 60 jointly recovered reader hits, previously 58. The cross-recording controls retained all six expected partners with zero false suggestions in both modes. Instrumental music yielded zero transcripts, speaker turns and voices. Speech under music retained the bicycle sentence and one voice.

After promoting both public fixtures into one library, run `python tests/ami_boundary_recovery.py EXE LIBRARY AMI_RTTM` to verify the two AMI windows and the 10 dB reader hit from reopened timelines. [AMI corpus](https://groups.inf.ed.ac.uk/ami/download/) · [LibriSpeech](https://www.openslr.org/12/)

### Noisy pauses around short speaker turns

On the frozen 10 dB reader mixture with a −60 dBFS noise floor, revision `f7e1f87c` labeled 3.160 s of 5.800 s of pauses as speech. Three 900 ms gaps accounted for 2.700 s. The updated short-clip path identifies a sustained, stationary noise floor relative to the recording, then trims only the interior of the affected turns. It uses 10 ms PCM frames, a 200 ms minimum noise run, and an 80 ms edge margin. It keeps the existing exact-zero rule for digitally silent gaps. The native diarizer settings and number of model passes are unchanged.

| Frozen noisy reader mix | `f7e1f87c` | Updated |
| --- | ---: | ---: |
| Any speech in known noise-only pauses | 3.160 s | 0.800 s |
| False overlap outside known two-reader intervals | 0.410 s | 0.310 s |
| Both readers at 14.010–14.380 s | 370 ms | 370 ms |
| DER against the constructed passage intervals | 39.53% | 16.14% |

The clean 10 dB mix retained the full 370 ms. The standalone AMI clip retained exactly FEO070 and MEE071 throughout 2.641–2.740 s. Its overlap-inclusive DER remained 17.31%, with 1.030 s of false overlap elsewhere. On three disjoint neighboring minutes, pooled DER remained 11.70% and false overlap remained 4.870 s. Both reopened browser modes played the AMI and reader hits from the original media. The middle 700 ms of each formerly bridged noisy pause played without a speaker entry.

All 156 clean mixes in the 0–25 dB sweep were rerun. Of 312 directed probes, 0 changed their recovered duration. Jointly recovered time was 83.550 of 115.440 s in both builds, with zero false speech in 904.800 s of inserted digital silence. All 42 full ingests matched the speaker-stage run. Both modes played all 84 intervals after reopening.

Repeating all 156 mixtures with fixed −60 dBFS backgrounds reduced speech in 904.8 s of noise-only intervals from 472.650 to 138.840 s. Jointly recovered overlap was 89.930 and 89.930 s. The two postprocessors shared identical, freshly inferred native turns. Pooled DER was 37.87% and 13.75% against the constructed passage intervals.

Two additional reader pairs were tested with independent background mixtures after freezing the settings. For each background there were 34.8 s of noise-only intervals over three gain levels. False speech changed from 20.31 to 10.53 s on white noise, 21.54 to 13.13 s on pink noise, and 26.19 to 25.01 s on repeated public AMI room tone. Weak speech at or below the background level remains a limitation. The recording-relative noise rule abstains when it cannot establish a stable floor and foreground contrast.

Across 42 full ingests, median end-to-end time was 17.90 s before and 23.48 s after, including 1.109 and 1.172 s for the speaker stage. In a same-session four-file comparison with alternating run order, median ingest was 23.650 and 23.975 s. The libraries retained 8,094,252 and 8,098,384 bytes, excluding the input media, workers and models.

Both reopened modes returned all six expected cross-recording voice partners with zero extra hits. Instrumental music yielded zero speech segments, speaker turns and voices. The speech-under-music control retained the bicycle sentence and one voice.

Reproduce the frozen noisy fixture and check its reopened timeline with `python tests/quiet_reader_overlap.py EXE dev-clean.tar.gz NEW_DIRECTORY --noise-floor`. The regression requires both mapped readers for the entire 370 ms, the expected single reader on both solo probes and at most 1.450 s of false speech across the known pauses. [LibriSpeech dev-clean](https://www.openslr.org/12/) · [AMI corpus](https://groups.inf.ed.ac.uk/ami/download/)

### Speaker turns in real AMI room tone

Six frozen reader mixes include 34.80 s of pauses filled with recorded AMI room tone. The bed is the 9.97 s annotation-free excerpt at 1975.23–1985.20 s in EN2002d. Two LibriSpeech pairs were each tested at −66, −54 and −42 dBFS. Against `4cc70a90`, the updated short-clip path reduced false speech from 25.01 to 20.87 s and overlap-inclusive, zero-collar diarization error from 48.66% to 41.50%. Missed reference speech stayed at 1.16 speaker-seconds. Both versions still returned speaker turns in 41 of 42 pauses, including 5.10 s across the six 9.30–10.20 s gaps.

The new rule measures changes in three bands over 50 ms windows. When all bands stay near the recording's low-energy background for half a second, it can shorten exposed speaker-turn edges with a 140 ms margin. Preserving the interior of continuous turns avoided cutting distant speech on neighboring meeting minutes. The rule runs locally on decoded PCM and uses the existing diarizer output.

| 156 mixes per condition, 0–25 dB | False speech in 904.8 s of pauses | DER | Correct joint speech, both versions |
| --- | ---: | ---: | ---: |
| Digital silence | 0 → 0 s | 2.96% → 2.96% | 83.55 s |
| Seeded white noise | 138.84 → 138.84 s | 13.75% → 13.75% | 89.93 s |
| Recorded room tone at −60 dBFS | 466.22 → 384.55 s | 37.35% → 31.32% | 87.47 s |

Every directed overlap probe kept its prior duration. Both reopened browser modes played the 99 ms AMI overlap and the full 370 ms reader overlap at 10 dB in the clean and noisy sources. DER stayed at 17.31% for the standalone AMI minute and 11.70% pooled over the three neighboring minutes.

Across 36 faint-solo probes using three real backgrounds, correctly attributed speech at −6, 0 and +6 dB remained 2.14, 4.07 and 4.44 s respectively out of 4.44 s at each level. The two other AMI backgrounds gave smaller reductions in false speech during the surrounding pauses, from 18.60 to 18.60 s and from 14.50 to 13.24 s. Those tests use different excerpts of the same meeting.

Median CPU postprocessing for the 156 room-tone mixes rose from 50.2 to 116.5 ms per file. Six alternating same-session full ingests on GOOD-CUBE had medians of 32.67 and 30.27 s across all stages, including 1.656 and 1.688 s for the speaker stage. Per-file ingest times varied in both directions. The two promoted libraries retained 1,603,024 and 1,603,021 bytes.

### The 9.30–10.20 s pause between reader passages

At `e76127f2` the native diarizer carried Speaker 2 across this 900 ms pause on all six room-tone fixtures. The PCM filter recognized the same 210 ms of steady noise in each mix. Its two 80 ms margins left only 9.50–9.55 s clear. The other room-tone rule found at most 300 ms of stable background in the gap and requires 500 ms. All six fixtures reuse the same AMI noise excerpt.

The short-clip path now checks possible pauses with the speech worker's existing local voice activity detector. It checks the whole passage and shorter, independently gain-normalized windows. The speaker stage can extend an existing acoustic cut only after those checks agree. An 80 ms margin protects speech at uncertain boundaries.

| Six public fixtures combined | Previous | Updated |
| --- | ---: | ---: |
| False speech at 9.30–10.20 s | 5.10 s | 0.76 s |
| False speech across all labeled pauses | 20.87 s | 13.74 s |
| Overlap-inclusive DER | 41.50% | 28.64% |
| Missed reference speech | 1.16 speaker-s | 1.16 speaker-s |

Each target pause still has 90–140 ms of false speech at its boundaries. Removing the margin cleared all six but erased 130 ms of previously detected faint speech across three probes. At 80 ms, all 138 faint-solo probes retained their previous speaker coverage and attribution. These include 36 passages inserted directly into the target gap and 48 further mixtures with varied insertion positions, readers, background offsets and signal-to-noise ratios.

Across 156 room-tone mixes spanning 0–25 dB, false speech fell from 384.55 to 264.15 s, false overlap from 69.60 to 50.00 s and DER from 31.32% to 22.54%. All 87.47 s of correct overlap survived. The 156 clean mixes stayed at 2.96% DER with no false speech in digital silence. The 156 white-noise mixes stayed at 13.75% DER with 138.84 s of false speech. Every directed overlap probe kept its duration across all three sweeps. The standalone AMI minute stayed at 17.31% DER and the three neighboring minutes stayed at 11.70% pooled. Reader and review modes played both speakers through the full 99 ms AMI hit and the full 370 ms reader hit after reopening.

After GOOD-CUBE recovered from host memory pressure, all six source pairs completed on their first attempts in 12 fresh libraries with alternating build order. Median full ingest was 18.21 s at `e76127f2` and 18.28 s on the updated build. The six promoted libraries occupied 2,025,082 and 2,025,599 bytes respectively. The 156-file room-tone sweep measured 65.5 and 97.9 ms per file for the pause decision, including the updated validation worker call.

An actual ingest interrupted by a failed Whisper allocation resumed with its original job ID and run and retained its checksummed media stage. A controlled worker failure exercised the updated CLI under normal memory conditions. The interrupted stage and `worker_memory` failure kind were recorded, and the normal worker resumed the same job. Failed and resumed attempts are excluded from the fresh-ingest times above.

### Local contrast in two other AMI rooms

Four 45-second excerpts from IS1009c, IS1008a, TS3003a and TS3007c were ingested from scratch against `20c48fcd`. Each recording also had a matched copy with four faint, same-recording words inserted at −6 or 0 dB relative to the local room sound. IS1008a was the tuning recording for this change. DER includes simultaneous speakers and uses no scoring collar. False speech counts elapsed time with a speaker label during annotated absence of both words and nonverbal vocalizations.

| Recordings | False speech, baseline → candidate | DER, baseline → candidate |
| --- | ---: | ---: |
| Idiap originals | 3.200 → 2.540 s | 10.36% → 9.37% |
| TNO originals | 1.000 → 1.000 s | 8.96% → 8.96% |
| All four originals | 4.200 → 3.540 s | 9.63% → 9.16% |
| Four matched copies | 7.365 → 7.365 s | 14.49% → 14.49% |

The IS1008a recording had 17.97 dB of overall contrast. Its diarizer assigned one continuous speaker across the reference pause at 173.020–173.930 s. The short-clip path now checks local contrast and speech activity on both sides of a dip. Confident transcript words and competing speaker turns can veto a cut. On IS1009c the word “we” vetoed a dip that the acoustic checks alone would have accepted.

In IS1008a, 173.200–173.860 s cleared. The two edges retained 250 ms of false speech. Simply dropping the 80 ms margins would still leave 100 ms and cut 10 ms of the next annotated speech. The number of natural pauses with any false speaker label stayed at 23 of 25. Seven of the eight speaker timelines stayed identical.

All eight original faint probes retained their correct speaker for the full 370 ms. Among the 16 inserted probes, both builds had five full matches, two partial matches and nine misses. At the matched IS1008a pause, the word “something” retained the correct speaker and one extra speaker for all 370 ms. Reproduce the IS1008a comparison fixture with `python tests/ami_local_pause.py EXE IS1008a.Array1-01.wav NEW_DIRECTORY`. The test generates and checks both fixture hashes, then verifies the promoted timelines through the CLI. [Public AMI source audio](https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus/IS1008a/audio/IS1008a.Array1-01.wav)

Both builds reopened in reader and review mode. Across those four sessions, 60 correct-speaker results played and 36 reference misses were checked by playing the source. The target pause and matched insertion were also replayed through their result buttons. The reader served the expected source bytes, sought to the selected turn and advanced through the test window while decoding audio.

Median full ingest across eight fixtures was 26.25 s on the baseline and 26.82 s on the candidate. The first baseline ingest after a workstation restart took 58.29 s. Repeating that recording with both builds warm and fresh libraries took 24.51 and 24.30 s respectively. Across the other seven pairs, the median per-file difference was +0.40 s. The eight-recording libraries occupied 2,365,457 and 2,366,242 bytes after promotion.

## Revisable recording history

The integration executable with SHA-256 `931d58f27459f8c571e29305e7118b8b95e331ba9ccc566b1c9ae255290ae53b` ingested seven public or generated sources into one library using the large-v3 multimodal configuration. All stage digests matched. An intentionally unavailable vision worker interrupted A. Retry resumed the same job, preserving the OCR digest and write time. The failed job had no published title hit. Promotion made it searchable, and another ingest reused the finished job. The final reader presented frame 69 at 2.76 seconds and played from it. Its saved pixels matched an independent FFmpeg decode, and the served recording matched the input SHA-256.

| Input in ingest order | Published observations | Checked stages | Catalog bytes after promotion |
| --- | ---: | ---: | ---: |
| A | 38 | 11 | 172,032 |
| B | 30 | 11 | 212,992 |
| C | 52 | 11 | 258,048 |
| D | 37 | 11 | 294,912 |
| E | 26 | 11 | 327,680 |
| F | 24 | 11 | 344,064 |
| film | 1,633 | 11 | 2,060,288 |

A and B are 12-second mirrored cup/cat clips. A includes an eight-frame overlay, a spoken off-screen dog and a copy date. C is a 12-second title and dialogue excerpt from *Tears of Steel*. D and E contain an astronaut portrait and a stationary motorcycle in reverse orders, with camera pans, a cut, partial occlusion, dimming and overlapping synthetic lines over music. F is independently filmed walking footage along a snowy fence line. The last input is the full *Tears of Steel* film. The final catalog contains 1,840 observations. The library and its retained stage files occupy 87.5 MiB. The film transcript recovered 272/335 reference word occurrences within one second of the subtitle cue. [Scikit-image sample images](https://github.com/scikit-image/scikit-image/tree/v0.24.0/skimage/data) · [Tears of Steel](https://mango.blender.org/) · [Al Nash, BLM Montana/Dakotas, fence walk](https://commons.wikimedia.org/wiki/File:Gimbal_shot_walking_along_fence_line_(49716812698).webm)

| Held-out D/E outcome | Unedited | After a fixture review of the two portrait captions |
| --- | ---: | ---: |
| Correct support | 4 | 6 |
| Correct abstention | 6 | 6 |
| Missed support | 2 | 0 |
| Unsupported assertion | 0 | 0 |

All seven recordings were queried with the final executable, SHA-256 `1277bb407d406987cfbfda071fa4b5adf778f650e9cdc253260a8b544da8d996`. Following the change to present competing transcript suggestions, that executable also ingested a fresh A/D/E library through promotion. The older dog passage remained retrievable beside a competing bicycle transcript, each labeled as a possible match.

The 12 outcomes include both directions of the order question on each clip and eight controls over the pair. The two misses were rephrasings of the same visible smile. On a disposable backup, recording the visible expression as an owner correction supplied both answers with a playable citation. Automatic expression recognition remains unqualified. The detector first sampled the second object 4.6 seconds after the cut on D and 3.0 seconds after it on E. In Chrome each of the four cited source moments played with one click. On A, changing a classification took three automated clicks plus text entry. A saved comparison reflected the change and then the withdrawal when reopened.

On the seven-recording library the first A transcript with the off-screen dog ranked **2** for the paraphrase about the animal left at home, compared with **1** before D, E, F and the film were added. Exact transcript wording, related speech and sampled sightings are identified individually in the answer. On the natural fence walk the visual fence question returned two related citations from F. At 5 and 10 seconds its generated captions described the fence. At 15 seconds a caption called the foreground metal bars a bench. An independent decode showed a fence line and metal bars. The questions assigning a builder and asserting a crossing received no supported action or identity.

A separate synthetic catalog grew from 10 recordings and 1,001 observations to 1,000 recordings and 100,001 observations, including repeated object labels. The catalog grew from 282,624 to 13,754,368 bytes. The packaged CLI returned all 1,000 correct orderings in 0.304 seconds in one run. An older, distinct spoken target remained first. This checks catalog growth and known-target lookup. The synthetic rows have no media or inference artifacts. Broader archive precision and cold performance need independent workloads.

Chrome also opened each side of a reviewed before/after event at 4.00 seconds, reopened a read-only review and abstained after the event review was cleared. Another reader test corrected a generated cover-art caption, then reopened the owner text and original caption together. Calendar precision, overlapping sources, duplicate names, link rejection, legacy schema upgrades, backup/export and withdrawal are covered by the history and question tests.

To reproduce, use `tests/history_corpus.py` for A/B/C and `tests/history_stress.py generate` for D/E, then ingest and promote D/E, the fence recording and film into the same library. Run the stress script's `score` and `play` commands with the executable, library and generated manifest. `tests/claim_reader.py` and `tests/sequence_reader.py` take an executable and the A/B/C library. `tests/history_reader.py` and `tests/history_scale.py` take the executable and use disposable fixtures.

## Open release gates

Additional qualification covers held-out speech under music, missed short speakers, independently labeled scene/event and object-track accuracy, equal-output cold and warm performance, migration of reviewed legacy libraries and a repeat disconnected clean install on the eventual release candidate. The second-host portable install and fresh ingestion passed at `5973d30e`. [Scope and acceptance tests](PARITY.md)
