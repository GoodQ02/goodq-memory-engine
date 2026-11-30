# GoodQ public rebuild

GoodQ aims to turn a local recording into a searchable timeline. A result should open the image or audio that supports it. Someone using the library should be able to correct a transcript, leave a person unidentified, and find the same evidence after reopening or moving the library.

This is a design-stage branch. The first target is an offline Windows desktop with a 16 GiB NVIDIA GPU and 64 GiB of system memory.

## First working feature

Import a video, find text visible late in the recording, and open the corresponding frame. Also search for an invented string from a blank-frame control. It must yield zero literal OCR hits. Run the entire path through the application's real import, search and playback interfaces. Record the source hash, stream, presentation timestamp, image region, raw reading, model revision and review state so the result can be checked independently.

Start each increment with a failing acceptance test. Use an operator-supplied recording locally and an independently generated, redistributable clip in public tests. The public clip should put audio before video in stream order, show a brief overlay near the end, and let audio continue past the last picture. A missing private fixture must be visible in a qualification report.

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
