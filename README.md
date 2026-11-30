# GoodQ public rebuild

GoodQ aims to turn a local recording into a searchable timeline. A result should open the image or audio that supports it. Someone using the library should be able to correct a transcript, leave a person unidentified, and find the same evidence after reopening or moving the library.

The first implemented feature is a Rust CLI for targeted video OCR. It runs locally on CPU with pinned PP-OCRv6 medium models. The broader design targets a Windows desktop with a 16 GiB NVIDIA GPU and 64 GiB of system memory.

## First working feature

Build with `cargo build --locked` (Windows MSVC tested). For an offline build, populate the Cargo cache first and add `--offline`. Put FFmpeg and FFprobe on PATH. For import, set `GOODQ_OCR_PYTHON` to a local Python interpreter with PaddleOCR 3.7.0, PaddleX 3.7.2 and ONNX Runtime 1.23.2. Set `GOODQ_OCR_DET` and `GOODQ_OCR_REC` to the respective PP-OCRv6 medium ONNX model directories containing inference.onnx, inference.yml and inference.json. Import verifies the pinned files and reuses one OCR worker across all selected frames.

Pass the library path, source video and desired times in milliseconds from the first displayed picture. This example indexes two frames. The search returns a frame ID, raw OCR text, bounding box in source pixels and recognizer score. Use the returned frame ID with `open` to save a verified PNG to a new path.

```powershell
$goodq = ".\target\debug\goodq.exe"
& $goodq import example.sqlite input.mp4 0 850
& $goodq frames example.sqlite
& $goodq search example.sqlite "ORBIT"
& $goodq open example.sqlite 2 opened-frame.png
```

The standalone SQLite library holds the lossless frames, source identity, selected stream, presentation timestamps, model revisions and unreviewed OCR regions. Search uses FTS5 literal phrase matching. Every read command opens the library read-only and runs without OCR dependencies. Import commits all selected frames together.

Run `python tests/generated_ocr.py --cli ./target/debug/goodq.exe` with the import environment configured to exercise a shareable clip containing a blank opening, a late overlay and a longer audio tail. The test creates fresh media, compares the opened pixels against a separate sequential decode by frame number, then closes and reopens the library and repeats. For a private reference recording, use `python tests/ocr_slice.py --help` for the explicit fixture, timestamp and expected result arguments.

## Proposed implementation

| Responsibility | First implementation to evaluate |
| --- | --- |
| Media and jobs | A Rust application identifies streams, preserves their time bases, schedules bounded decode and inference work, and resumes by source, inputs, settings and producer revision. Use the existing FFmpeg decoder. |
| Evidence and review | SQLite transactions bind observation IDs, absolute intervals, artifact hashes, promotion decisions and owner corrections. Publish verified artifact files before committing their references. Staged output stays out of ordinary library search until promotion. |
| Search | Start with FTS5 and exhaustive vector comparison. Measure retrieval quality and latency before adding an approximate index. Keep exact OCR, speech and similarity matches distinguishable in the reader. |
| Perception | Reuse an offline OCR reader and speech recognizer first. Preserve stereo source audio, anonymous turns, confidence semantics, frame regions and failure reasons. Process continuous speech independently of visual cuts. |
| Resource use | Give one scheduler ownership of the GPU. Reuse loaded models within bounded batches and retain cancellation, progress and retry at observation or interval granularity. Measure load time, inference, transfers and end-to-end wall time. |
| Reader | Use one library with source-scoped navigation, keyboard-operable playback, timed evidence, and durable corrections. Verify a displayed frame and its source identity after seeking or switching recordings. |

## Experiments and acceptance

1. Compare decoded beginning, late interval and stream tails against independent media probes. Reopening an identical source must preserve its identity. Relocation must resolve by verified content. [FFprobe](https://ffmpeg.org/ffprobe.html)
2. Qualify OCR using text, genuine short words and no-text controls through search and playback. Compare changes in model or execution backend separately. [PaddleOCR](https://www.paddleocr.ai/latest/en/version3.x/algorithm/PP-OCRv6/PP-OCRv6.html)
3. Compare speech coverage and absolute timestamps on dialogue, clipped phrases, music and speaker overlap. Measure voice attribution separately. A native Windows speech worker is a candidate for simplifying deployment. [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)
4. Compare a shared multimodal embedding space against specialist retrieval for text, images, movement and sound. Store intervals and modality so the reader can explain what matched. Require held-out retrieval measurements before retiring any representation. [EmbeddingGemma 2 model card](https://huggingface.co/google/embeddinggemma-2) · [SQLite Vec1](https://www.sqlite.org/vec1doc.html)
5. Add boxes, tracks, candidate face and voice matches, events, relationships and evidence-linked answers. Test recurring identities across two recordings with reviewed matches and look-alikes. Preserve conflicting observations and allow an answer to abstain.
6. Exercise interrupted writes, retry, duplicate import, index rebuild, correction persistence, export, and exact derivative removal. Measure cold and warm runs against equal output coverage. Qualify clean offline installation, operation and restore with the exact distributable payload. Standalone audio, image and document intake and existing-library compatibility require their own acceptance evidence.
