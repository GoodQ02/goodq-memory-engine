# Can the rebuild replace dev?

Keep dev available for daily use. The rebuild retrieves exact video evidence, supports browser identity correction and undo, and can link a reviewed appearance to a dated interval. Its large-v3 configuration met the dev speech targets on the frozen public fixtures. Migration, broader search and unattended operation still have open gaps.

The initial comparison pins rebuild `d4f643aa` and dev `a1d5a91a`. The browser, interval and large-v3 rows below incorporate subsequent public-fixture runs. **Verified** describes a specific fixture outcome. **Partial** means a narrower workflow exists or quality differs. **Missing** means no corresponding user path was found. **Open** means the evidence is insufficient. Dev source establishes which interfaces exist. Fixture runs establish their observed behavior.

## Where a switch changes the outcome

| Workflow | Result at these revisions | Evidence or remaining difference |
| --- | --- | --- |
| Ingest one recording and reach searchable evidence | Verified on generated video | An interrupted vision stage resumed from saved OCR. Promotion made the recording visible. An exact negative returned zero hits. The lifecycle test is `tests/test_library.py`. |
| Import a mixed library | Partial | Explicit video, audio, still images and text-layer PDFs have rebuild intake paths. Dev also has a watched inbox and TXT, Markdown and DOCX producers. A fresh rebuild ingest of a generated Markdown document failed in the media probe. Dev's document-caller fixture passed. Image metadata and document chunk/provenance equivalence remain open. |
| Read visible words and reopen the exact pixels | Verified on timed overlay and blank controls | Automatic ingest found an eight-frame title. Browser search reopened the exact source frame at 2.48 s, and all 242 blank control frames yielded zero OCR regions. Very brief or moving-background overlays can still be missed. [Full-film sampling cost](QUALIFICATION.md#brief-title-recovery-and-full-film-cost) |
| Find speech, including under interference | Verified on frozen meeting, film and generated music controls with large-v3 | Clean and noisy meeting edits reached 37 and 77. The noisy target “plain text file” reopened in search. Broader music, language and noise generalization remains open. The earlier six-file scores below used a different speech configuration. |
| Separate speakers and recognize sounds | Partial | The rebuild stores anonymous turns, voice exemplars and searchable CLAP windows. On the AMI minute it separated three speakers from the excerpt alone and four with a sample-matched longer original. Both brief fourth-speaker turns played after reopening. The second speaker in the annotated overlap was still missed. Dev also exposes audio metadata, transcript-derived music/event cues, time hints and acoustic enrichment. Sound similarity alone does not establish a labeled event or its boundaries. |
| Find scenes by appearance, caption or object | Partial | The rebuild has image embeddings, captions, object boxes and within-shot tracks. Its bridge query ranked first. A flag was mislabeled as a tie. Equivalent coverage for short shots, crops, captions, tracking and label accuracy remains open. The two systems split the public film into 146 and 19 scenes respectively. |
| Compare object or place sightings across recordings | Partial, reviewed detected boxes verified | A reviewer confirmed one tie and rejected a look-alike, restarted the reader and played both source clips. The rebuild starts with same-class detections. Dev also accepts a user-selected region or reference frame. A missed detection or a place with no box still needs a review path. |
| Find the same face or voice in another recording | Partial | Both ranked the corresponding presenter first on the public pair. The rebuild supports individual assignments, correction, history and undo. Dev also supports grouping unknowns, missed-cameo scans, review previews and roster checks. |
| Review identities from the reader | Verified for the public appearance and narrator fixtures | Create a person from an unknown face, correct and undo assignments, restart and reopen the live saved view and its history. The separately assigned voice reopened as voice evidence and returned zero on-screen appearances. |
| Review a date with conflicting sources | Verified for a recording or a reviewed interval | A reviewer can retain the common month, leave the day unresolved and play both original sources. An optional interval must contain both date observations. Broader time hints and inference across missing evidence remain partial. |
| Save a month, filter by person and play the evidence | Verified at recording and interval level | In a two-part compilation, June returned the face at 5 s and July returned zero appearances despite a spoken mention in July. Saved views reopened with month precision and both date citations. Existing recording-wide decisions remain recording-wide. |
| Combine search modes or save other collections | Partial | The rebuild has lexical, semantic text, image and sound commands plus live saved month/person views. Dev has combined ranking, structured time ranges, entity and episode filters, and general saved collections. A June view cannot stand in for an arbitrary saved query. |
| Interpret a scene and inspect claims about people | Partial | The rebuild links evidence by time, exposes original observations and stores reviewed identities. Dev separately projects name mentions, visible people, entities, relationships, sentiment and emotion. Its public film retained entities in 17 of 19 scenes, sentiment in ten and emotion segments in three. These counts establish presence only. Equivalent structured claims, contradictions and their review remain missing. |
| Retrieve citations, summarize and browse an entity or episode | Partial | Rebuild `ask` retrieves cited passages. Owners can label events with citations inside one recording. Dev exposes entity profiles, recording and temporal summary jobs and episode navigation. Equivalent grounded synthesis and cross-recording episode browsing are missing. Summary accuracy remains open on both. |
| Browse, correct and play evidence | Partial | Rebuild offers a loopback reader, timeline, source playback and saved lossless frames. CLI text corrections survive reindex and backup. Dev also exposes evidence crops, audio excerpts, desktop playback and broader review workbenches. Reader parity for edits and operator actions remains incomplete. |
| Stage, retry, withdraw, restore, back up and remove | Verified for the rebuild fixture lifecycle | Generated media exercises retry, review preservation, withdrawal, republication, reindex, backup and scoped removal using ID and source hash. Relink and JSON export exist. Interruption at every write boundary, concurrent recovery and equivalent behavior for dev consumers remain open. |
| Validate materialized evidence and audit changes | Partial | Dev has a scoped ledger for validation, promotion, rejection and supersession, and reconciliation for vector delivery. The rebuild checks staged artifacts and publishes locally. An equivalent reviewable transition history, rejection/supersession workflow and compatibility with existing consumers remain open. |
| Operate an unattended library or integrate another consumer | Partial | The rebuild records job state and stage failures. Dev supplies ingest requests, queue and supervisor views, resource and model status, run evidence and recurrence reports, plus a read envelope and governed writes. Equivalent operator and external-consumer coverage has not been demonstrated. |
| Bring an existing library or install offline on a second host | Missing migration; offline install verified at `5973d30e` | A rebuild backup restores a rebuild library. There is no supported dev-store importer. On a second Windows host, the clean portable CPU install verified 40,747 files, ingested the public fixture through 11 stages and promoted 31 observations. Initial and reopened searches agreed before networking returned. The runner reported an adapter-restoration failure after qualification. Repeat on the release candidate. |

## What the head-to-head measured

The retained six-file comparison used rebuild `c7eee1a0` and the same dev revision above, in separate empty libraries on one 16 GiB RTX 4070 Ti SUPER workstation with 64 GiB RAM. The figures in this table belong to that historical run. A later comparison at `5973d30e` used the large-v3 speech configuration.

| Public-fixture measure | Rebuild | Dev |
| --- | ---: | ---: |
| Frozen search checks passed, including an absent phrase | 9/11 | 7/11 |
| Clean / +5 dB noisy meeting edits, 153 reference words | 45 / 97 | 37 / 81 |
| Film subtitle words found within one second of their cue | 224/335 | 263/335 |
| Six-file ingest through promotion | 10m 23s | 30m 28s |
| Retained working files and library | 64.5 MiB | 372 MiB |
| Peak whole-device VRAM | 10.50 GiB | 14.36 GiB |

The two rebuild-only hits were the film overlay “MEMORY OVERWRITE” and the bridge scene. The first spoken “robot hand” ranked first in the rebuild and second in dev. Both missed exact spoken “memory overwrite complete.” Dev's semantic text search recovered the surrounding scene. Dev's run included a retry and two clean-meeting vector points remained unsynced after SQLite promotion. Models were preinstalled and caches could be warm. Different transcripts, samples and scene boundaries preclude an equal-output speed claim. Independent single-fixture trials have their own scores and conditions. [Public fixture qualification](QUALIFICATION.md)

At `5973d30e` against dev `a1d5a91a`, the nine-file run found 10/12 versus 8/12 positive text and visual targets. Nine versus two opened inside the target window. Both literal searches passed the absent-phrase control. Ingest through promotion and reconciliation took 12m 09s versus 25m 59s. A subsequent film and title-card rerun at `90a8f79f` closed the eight-frame overlay miss. The full nine-file score at that revision remains unmeasured. [Title-card and film results](QUALIFICATION.md#brief-title-recovery-and-full-film-cost)

## Comparison coverage

The audit traced all 20 dev profile entries in `configs/ingestion_capability_profiles.yaml`: transcription, OCR, captions, objects, faces, DINO and CLIP image features, tags/entities, audio metadata, speaker merge, transcript music/events and time hints, acoustic emotion, wav2vec2 enrichment, CLAP handoff and audio embeddings, sentiment, text emotion, local VLM and local LLM serving. The table groups them by what a user can retrieve or review. Feature extraction alone cannot establish equivalent search, grounded interpretation or correction.

Outside those profiles, the comparison follows dev's `cli/watchdog.py`, promotion and materialization, and the API families for ingest, identity, media, scenes, sightings, search, timeline, summaries, system, runtime, metadata, run index/summary and recurrence. The corresponding rebuild entry points are `src/main.rs`, `src/app.py`, `src/staging.py`, `src/catalog.py`, `src/reader.py`, `src/filming_dates.py`, `src/sightings.py` and `src/snapshot.py`. Some dev surfaces were checked in source only. The comparison does not certify every endpoint, optional model or desktop console.

The dev roadmap separately tracks private asset custody, workstation agent integrations and deferred higher-order memory. Those entries have their own acceptance gates. They do not establish shipped video-library features. For public packaging, the rebuild supplies checksummed components and lists model sources separately. Distribution eligibility of a complete offline worker and model payload remains a separate release decision. [Model sources and licenses](MODELS.md)

## Approximate speech search in the reader

After an empty literal search, the reader can suggest one spoken passage. The pinned local encoder ranks published speech vectors by cosine similarity. A score of at least 0.65 is required. The result displays the stored wording and uses the existing evidence ID for playback. A reader process caches up to 32 query vectors in memory; later searches still read the current library and incorporate owner corrections.

| Public query | Browser outcome |
| --- | --- |
| “memory overwrite complete” | Zero exact matches. The first and only suggestion played “Memory override complete!” at 537.70 s in *Tears of Steel*. |
| “pack a blue compass” (held out) | Zero exact matches. The first and only suggestion opened “Pack the cobalt compass.” at 4.04 s in the separate speech-under-music recording. |
| “quantum marmalade” and “ceramic teapot warranty” (second query held out) | Zero exact matches and zero spoken suggestions for both queries. |
| Exact speech “robot hand” and OCR “COPPER LANTERN” | Exact result order matched the native literal path. Playback opened the film line and the eight-frame title in their reference windows. |

These cases passed in Chrome on saved public libraries, including a fresh reader process. The searches preserved the library files byte for byte. The two positive and two negative examples establish fixture behavior; broader paraphrase precision and recall remain open. Reproduce with `python tests/approximate_speech_reader.py EXE NINE_FILE_LIBRARY OVERLAY_LIBRARY`.

## Remaining work in priority order

1. **Cross-recording voice and identity review.** On seven public audiobook clips, the verifier-enabled rebuild returned all six paired source moments and an empty result for the unpaired reader after reopening. Dev's individual samples also got all six, while its persisted speaker groups merged two readers. Qualify short speakers, changed microphones and identity-group correction and undo. [Voice benchmark](QUALIFICATION.md#cross-recording-voice-on-good-cube)
2. **Broader speech and visual coverage.** The generated short line under music passed. Qualify quieter natural speech, multilingual speech, overlays over moving footage and arbitrary-region or whole-frame place sightings.
3. **Richer retrieval.** Extend reviewed month/person searches to arbitrary calendar ranges and general saved collections. Ground summaries and entity or episode navigation in playable sources.
4. **Migration and release.** Migrate a disposable dev library with reviewed identities, corrections, saved collections and partial dates. Compare review meaning and playable citations. Repeat disconnected installation on the eventual release candidate.
5. **Daily operation and integration.** Qualify watched intake, additional document types, unattended recovery and external consumers through their supported workflows.
