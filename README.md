# GoodQ

GoodQ turns local recordings into a searchable evidence library. Each hit retains its recording, position, producer output and review state. The Windows CLI uses Rust for frame selection, decoding orchestration and the standalone OCR database. The multimodal pipeline uses local inference workers and SQLite. The reader plays the source recording and can display the lossless frame used for an observation.

## Ask about a recording

Open **Ask about the recordings** in the reader. Try “Which recording shows the cup before the cat?” Open either citation to inspect its frame and play that moment. The comparison uses the first sampled detection of each label. You can also choose two labels, scope the comparison to a recording or a reviewed interval, and bookmark it. Reopening the bookmark queries the current library.

Each answer identifies what its sources support. A transcript can establish what was said. A generated caption can suggest a scene to inspect. A question about a filming month needs a reviewed date covering the cited moment. In `serve-review`, open **Review the description** to correct a caption or other text beside its source. The original stays visible when you reopen the correction.

For “Which recordings show this object before and after the move?”, confirm the object matches, review the filming months, and create an event from its source moments. In the history panel, select the reference object and event, then review the specific dates that bound the event. You can attach a sourced place and a separate personal recollection. The reader shows which sightings fall on each side, with their sources. A changed citation or an overlapping month can leave a comparison unresolved. [Recording history qualification](QUALIFICATION.md#revisable-recording-history)

## Open a library

```powershell
$job = .\goodq.exe ingest .\library .\recording.mp4 | ConvertFrom-Json
.\goodq.exe promote .\library $job.id
.\goodq.exe find .\library "garden"
.\goodq.exe serve .\library
```

Open the printed loopback address. Ingest writes checksummed artifacts under a content- and configuration-specific job ID. A retry resumes completed stages. Promotion makes the timeline visible. Keep the original media available for playback. Saved OCR frames and evidence remain readable independently.

If a worker reports a memory allocation failure, the job records `failure_kind` as `worker_memory` and `active` identifies the interrupted stage. Once memory is available, rerun the original ingest command with the same build, source and library. The importer verifies each completed artifact before reusing it. Use a fresh library when measuring full-ingest time.

| Task | Command following `goodq.exe` |
| --- | --- |
| Inspect a recording | `recordings LIB`, `timeline LIB JOB`, `related LIB EVIDENCE` |
| Search text, images or sound | `find LIB PHRASE`, `semantic LIB QUERY`, `similar LIB QUERY`, `sounds LIB QUERY` |
| Check a claim and retrieve its sources | `ask LIB QUERY` returns `supported`, `related_passages` or `insufficient_evidence`. Clients that checked for `evidence_found` should inspect the new status and the individual claims. Each claim lists supporting and related evidence IDs. |
| Compare two first sightings | `sequence LIB OBJECT_A OBJECT_B [JOB [START END]]`. START and END select an existing reviewed interval in source seconds. |
| Compare reviewed sightings around a dated event | `history-options LIB` lists references and events. Use their evidence IDs with `history-compare LIB REFERENCE EVENT`. |
| Review text | `correct LIB EVIDENCE "reviewed text"`, `reindex LIB` |
| Review a filming month | `filming-dates LIB JOB` lists source dates and decisions. In `serve-review`, open **Filming dates**, inspect both sources, and choose **Save month and year**. |
| Find reviewed filming months across the library | Select **Reviewed filming month** under **Search library by**, enter a month such as **June 1994** and search. In `serve-review`, choose **Save view**. Opening the saved month runs the filter against the currently published recordings and provides both source links for each decision. |
| Narrow a month view to a person | Choose **Person appearing on screen**, then **Save view**. In a dated compilation, select **Limit to a recording interval** when filing each month and enter its start and end in seconds. The filter uses the face sample time inside each reviewed interval. Older whole-recording decisions keep their original scope. |
| Use month views from the CLI | `find-month LIB "June 1994" [PERSON_ID]`, `save-month-view LIB "June 1994" [PERSON_ID]`, `month-views LIB`, `open-month-view LIB VIEW_KEY` |
| Record an event | `event LIB "event title" EVIDENCE_ID ...` links an owner-reviewed event to its source intervals |
| Review a face or voice | In `serve-review`, open a face or voice observation and choose a person or **Create person…** under **Reviewed identity**. **Save identity** records the decision. Choose another person or **Unknown** to correct it. **Undo last assignment** restores the previous decision. The read-only reader displays its history. The CLI also supports `matches LIB EVIDENCE`, `person LIB NAME`, and `assign LIB EVIDENCE PERSON_ID` or `unknown`. |
| Find a voice in another recording | Open a voice observation and choose **Find this voice in other recordings**. Listen to the reference and each suggested passage. An empty list means no other published recording met the similarity threshold. The CLI exposes the same result through `voice-suggestions LIB VOICE_ID`. Naming a person requires a separate review decision. |
| Reopen reviewed identities | `people LIB`, `appearances LIB PERSON_ID` |
| Compare a detected object across recordings | `sightings LIB OBJECT_ID`, `review-sighting LIB OBJECT_ID CANDIDATE_ID confirmed\|rejected\|candidate`, `sighting-references LIB` |
| Move source media | `relink LIB JOB NEW_SOURCE_PATH` verifies the content hash |
| Export or back up | `export LIB JOB` writes JSON to stdout. `backup LIB NEW_DIRECTORY` creates a directly usable library with all promoted and withdrawn evidence and owner edits. Copy source recordings separately. |
| Withdraw a recording | `withdraw LIB JOB` hides it from search and playback. Promoting the job again restores visibility. |
| Remove one recording | `forget LIB JOB SOURCE_SHA256` deletes the catalog entries and owned job artifacts. Its scope is the selected library. Source files and independent backups are separate. An interrupted removal can be retried with the same ID and hash. |

In the local reader, search **Evidence text** for a phrase. If there are zero exact matches, choose **Find similar speech** to look for a remembered line. A suggestion shows the stored transcript, carries the **Approximate spoken match** label and opens the original recording at that passage. Weak matches leave the list empty. This lookup uses the configured local text encoder and published speech evidence, including owner corrections.

For an exact-frame OCR library, pass times in milliseconds from the first displayed picture. `import example.sqlite input.mp4 0 850`, `search example.sqlite ORBIT` and `open example.sqlite FRAME_ID output.png` use the standalone SQLite file. `frames example.sqlite` reports stream, presentation timestamp, time base and hashes. A full video ingest samples scene changes and adds a frame about every five seconds. When a changed picture stays nearly still for at least 160 ms and falls between those samples, ingest also checks a frame near the middle of that interval. Text over moving footage can still fall between samples.

## Runtime and models

Build with `cargo build --release --locked --offline` from a populated Cargo cache. Development requires FFmpeg, FFprobe and Python 3.10 or newer with SQLite FTS5. The Windows bundle builder takes existing archives and writes to a new directory. It packages the reader runtime and FFmpeg, preserving their license files. Inference workers and model weights are supplied separately. The project license applies to the GoodQ code. Both Windows builders replace CPython’s original SQLite DLL using the pinned SQLite 3.54.1 x64 archive and check FTS5 before packaging. Supply the same patched SQLite version for independently configured Python workers that open library files. [SQLite 3.54.1 DLL archive](https://sqlite.org/2026/sqlite-dll-win-x64-3540100.zip)

```powershell
python scripts/build_bundle.py --exe target/release/goodq.exe --python-zip python-3.10-embed-amd64.zip --sqlite-zip sqlite-dll-win-x64-3540100.zip --ffmpeg-zip ffmpeg-n8.1.2-34-g9b6c8969e0-win64-lgpl-shared-8.1.zip --out GoodQ
```

Set the following variables in the calling process. Model variables refer to unpacked local directories except for the diarization GGUF and voice ONNX file. GoodQ verifies pinned model files before inference. The tested GPU configuration uses a 16 GiB NVIDIA card and 64 GiB system memory. [Offline model sources](MODELS.md)

| Variable | Value |
| --- | --- |
| `GOODQ_PYTHON` | Optional override for the bundled library interpreter |
| `GOODQ_DEVICE` | `cpu` (default) or `cuda` for Torch and CTranslate2. OCR, box detection and diarization run on CPU. |
| `GOODQ_OCR_PYTHON`, `GOODQ_OCR_DET`, `GOODQ_OCR_REC` | PaddleOCR 3.7.0, PaddleX 3.7.2 and ONNX Runtime 1.23.2 with OpenCV. Use the PP-OCRv6 medium detector and recognizer ONNX directories. |
| `GOODQ_ASR_PYTHON`, `GOODQ_ASR_MODEL` | faster-whisper 1.2.1 and CTranslate2 4.8.1. Default weights are Systran faster-whisper-medium. CUDA requires compatible cuBLAS and cuDNN DLLs. |
| `GOODQ_VISION_PYTHON` | PyTorch 2.14.1+cu126, Transformers 5.25.0 and Pillow 13.0.0 |
| `GOODQ_CLIP_MODEL`, `GOODQ_CAPTION_MODEL` | LAION CLIP ViT-L/14 DataComp.XL and Salesforce BLIP image-captioning-base |
| `GOODQ_SOUND_MODEL`, `GOODQ_TEXT_MODEL` | LAION CLAP HTSAT unfused and sentence-transformers all-MiniLM-L6-v2 |
| `GOODQ_OBJECT_MODEL`, `GOODQ_FACE_MODEL`, `GOODQ_FACE_EMBED` | OpenCV Zoo YOLOX, YuNet and SFace ONNX directories |
| `GOODQ_DIAR_BIN`, `GOODQ_DIAR_MODEL` | NeMo-Speech.cpp 0.3.0 executable and pinned Nemotron-3-Diarization Q8_0 GGUF |
| `GOODQ_VOICE_MODEL` | WeSpeaker English VoxCeleb ResNet34 LM ONNX. The ASR worker combines up to three exclusive speech passages of 1.5–8 seconds per anonymous speaker. The longest passage supplies the playback reference. Requires sherpa-onnx 2.0.3. |
| `GOODQ_VOICE_VERIFIER` | Optional ECAPA waveform ONNX graph used alongside WeSpeaker during ingestion. The reader uses ECAPA when both voices have that evidence. Older observations remain comparable using WeSpeaker. Both comparisons run locally. See [model preparation](MODELS.md). |
| `GOODQ_PDFTOTEXT` | Installed Poppler pdftotext executable for text-layer PDFs |
| `GOODQ_PROFILE` | `multimodal` (default), or `core` for speech, OCR, image embeddings and video scene intervals |
| `GOODQ_ASR_VARIANT`, `GOODQ_SPEECH_GATE` | `medium` uses `vad` by default. To use the tested higher-quality GPU configuration, set `GOODQ_DEVICE=cuda`, point `GOODQ_ASR_MODEL` at the pinned large-v3 weights and set `GOODQ_ASR_VARIANT=large_v3`. This selects `supported`, which uses zero-temperature beam decoding, records whether a line overlaps detected speech or qualifies in a gap between voices and denoises recordings with predominant broadband noise. Explicit `vad` and `continuous` remain available. |

Standalone audio uses speech, anonymous local speaker turns and sound windows. Images use the visual pipeline. PDF page evidence comes from the embedded text layer. Named identity is an explicit assignment. Speaker numbers belong to one recording. Scene membership records temporal overlap. Model captions and candidate similarities remain separately identifiable.

When a short clip comes from a longer recording, the speaker stage can use the surrounding conversation. Run `goodq ingest LIB CLIP --speaker-context ORIGINAL.wav START_MS`, where the offset locates the first decoded audio sample of the clip in a local 16 kHz mono PCM16 WAV. Ingest verifies the entire excerpt sample-for-sample and records the context file hash and offset in the job policy. Only turns inside the excerpt enter the library. Voice exemplars and playback use the clip itself. Supplying a context file creates a separate processing job and increases diarization time. Ordinary ingest needs only the clip.

## Worker setup

Choose the 64-bit Windows builder interpreter and the matching embeddable archive for each worker.

| Worker | Builder | Embeddable archive | Wheel selection |
| --- | --- | --- | --- |
| Vision | CPython 3.14 | `python-3.14.10-embed-amd64.zip` | [43 locked wheels](scripts/vision-requirements.txt) |
| OCR | CPython 3.13 | `python-3.13.17-embed-amd64.zip` | [73 locked wheels](scripts/ocr-requirements.txt) |
| ASR | CPython 3.10 | `python-3.10.11-embed-amd64.zip` | Direct pins in the worker builder |

On a connected staging machine, use the matching Python interpreter to download the wheels. The vision lock selects the Windows CUDA 12.6 Torch wheel, which also runs on CPU.

```powershell
py -3.14 -m pip download --only-binary=:all: --require-hashes -r scripts/vision-requirements.txt --extra-index-url https://download.pytorch.org/whl/cu126 --dest vision-wheels
py -3.13 -m pip download --only-binary=:all: --require-hashes -r scripts/ocr-requirements.txt --dest ocr-wheels
```

Transfer the wheels and archives to the offline build machine. Run `scripts/build_worker.py KIND --python-zip ARCHIVE --sqlite-zip sqlite-dll-win-x64-3540100.zip --wheels WHEEL_DIRECTORY --out NEW_DIRECTORY` with the builder interpreter from the table. Repeat `--wheels` for additional local directories. The builder verifies archive fingerprints and locks every vision and OCR wheel by SHA-256. For CUDA speech, make the compatible cuBLAS and cuDNN libraries in the vision worker's `Lib/site-packages/torch/lib` available to the ASR process. [Worker qualification](QUALIFICATION.md#source-branch-and-worker-distribution)

For a permanent workstation installation, create `goodq.local.json` next to the executable. It maps the path variables in the table to local filenames or directories. Relative values resolve from the executable. Process environment settings take precedence. Keep this machine-local configuration separate from the redistributable application.

## Review tracked objects

For video, the multimodal profile also associates same-class object boxes across adjacent sampled frames within the same visual shot. Each track lists its constituent observations. Motion and identity between samples are uncertain.

To review cross-recording object sightings, run `goodq.exe serve-review LIB`. Open a detected object in the timeline and select **Find this object in other recordings**. Open a candidate to inspect the outlined box and play its source. **Confirm**, **Reject** and **Clear** save your decision about that pair. Use **Reviewed references** to revisit it after reopening. The standard `serve` reader can replay saved decisions. Ranking compares the colors and their arrangement inside detected boxes of the same original class. It can miss an object outside the sampled frames or when its appearance changes. Existing rebuild libraries use their saved source frames and the configured OCR worker for comparison.

## Verification

Run `cargo test --locked --offline`, then `python tests/generated_ocr.py --cli target/release/goodq.exe` and `python tests/test_library.py target/release/goodq.exe` with the workers configured. The fixture generator uses an FFmpeg build with Flite, drawtext and libx264. The tests create an original movie, exercise a failed stage and retry, compare exact decoded pixels, reopen, correct, withdraw, restore and back up the library. Run `python tests/brief_overlay.py target/release/goodq.exe` with Playwright and Chrome to verify the eight-frame title through automatic ingest, browser search and playback after reopening. See [public fixture results](QUALIFICATION.md) for measurements on independent recordings.

This branch is a release candidate in development. Earlier GoodQ production stores use a different schema. Keep a separate library for the rebuild. See the [feature comparison with dev](PARITY.md) for verified workflows, remaining gaps and proposed acceptance tests.
