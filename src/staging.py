"""Prepare immutable per-source evidence and resume previously verified stages."""
from contextlib import closing, contextmanager
import hashlib
from itertools import groupby
import json
from operator import mul
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
import uuid
import wave


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(4 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def execute(*args):
    if args[0] in ("ffmpeg", "ffprobe"):
        args = (args[0], "-protocol_whitelist", "file,pipe", *args[1:])
    return subprocess.run(args, check=True, stdout=subprocess.PIPE).stdout


class WorkerMemoryError(RuntimeError):
    """A failed worker reported that its allocator could not reserve memory."""


def run_worker(*args):
    # Forward diagnostics live. Retain only enough bytes to recognize a
    # message split between reads. An exit status alone is ambiguous.
    markers = (b"mkl_malloc: failed to allocate memory", b"ggml_assert(ctx->mem_buffer != null)")
    overlap = max(map(len, markers)) - 1
    tail = b""
    allocation_failed = False
    with subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
        while chunk := process.stderr.read1(8192):
            sys.stderr.buffer.write(chunk)
            sys.stderr.buffer.flush()
            data = tail + chunk.lower()
            allocation_failed |= any(marker in data for marker in markers)
            tail = data[-overlap:]
        code = process.wait()
    if code and allocation_failed:
        raise WorkerMemoryError("Worker memory allocation failed. Free memory and rerun ingest "
                                "on the same source and library to resume verified stages.")
    if code:
        raise subprocess.CalledProcessError(code, args)


def inference(kind, source, output):
    var = "GOODQ_ASR_PYTHON" if kind == "speech" else "GOODQ_VISION_PYTHON"
    run_worker(os.environ[var], "-I", Path(__file__).with_name("inference.py"),
            kind, source, output)


def stationary_noise_frames(samples, powers, floor, coefficient):
    """Find frames consistent with a steady noise floor below the foreground."""
    last = len(samples) - 1
    residual_powers = []
    noise_like = []
    for x, power in zip(samples, powers):
        if not 0 < power <= 3 * floor or len(x) < 4:
            residual_powers.append(float("inf"))
            noise_like.append(False)
            continue
        residual = [sample - coefficient * previous for sample, previous in zip(x[1:], x)]
        energy = sum(map(mul, residual, residual))
        residual_powers.append(energy / len(residual))
        # Preserve a structured or tonal signal even when its level matches the floor.
        noise_like.append(all(abs(sum(map(mul, residual, residual[lag:]))) <= .55 * energy
                              for lag in (1, 2, 3)))
    ordered = sorted(residual_powers)
    floor = ordered[last // 10]
    if not 0 < floor < float("inf") or ordered[last // 5] > 1.25 * floor:
        return [False] * len(samples)
    return [match and power <= 1.6 * floor for match, power in zip(noise_like, residual_powers)]


def room_tone_frames(samples, block):
    """Require sustained low variation in three bands before trimming colored backgrounds."""
    mask = [len(frame) == block for frame in samples]
    for width, limit in ((1, 1.65), (4, 1.65), (16, 2.64)):
        powers = []
        for frame in samples:
            if len(frame) != block:
                powers.append(float("inf"))
                continue
            # Differencing local sums measures changes at each timescale. The
            # recording-relative comparison cancels the constant band gain.
            band = frame if width == 1 else [
                sum(frame[i:i + width]) for i in range(0, block - width + 1, width)]
            changes = [b - a for a, b in zip(band, band[1:])]
            powers.append(sum(map(mul, changes, changes)))
        windows = [sum(powers[i:i + 5]) for i in range(len(powers) - 4)]
        floor = sorted(windows)[(len(windows) - 1) * 15 // 100]
        if not 0 < floor < float("inf"):
            return [False] * len(samples)
        quiet = [False, False, *(value <= limit * floor for value in windows), False, False]
        mask = [a and b for a, b in zip(mask, quiet)]
    return mask


def noise_pause_rules(frames, block):
    samples = [struct.unpack(f"<{len(frame) // 2}h", frame) for frame in frames]
    powers = [sum(map(mul, x, x)) / len(x) for x in samples]
    ordered = sorted(powers)
    last = len(ordered) - 1
    floor = ordered[last // 10]
    if floor == 0 or ordered[last * 9 // 10] < 100 * floor:
        return
    quiet = [x for x, power in zip(samples, powers) if power <= ordered[last // 5]]
    energy = sum(sum(map(mul, x[:-1], x[:-1])) for x in quiet)
    if not energy:
        return
    coefficient = sum(sum(map(mul, x, x[1:])) for x in quiet) / energy
    yield stationary_noise_frames(samples, powers, floor, coefficient), 20, 8, False
    # Broadband noise is already handled above. The additional rule needs
    # a full half-second of quiet and leaves 140 ms around either boundary.
    if coefficient >= .5 and block == 160 and len(samples) >= 50:
        yield room_tone_frames(samples, block), 50, 14, True


def exclude_pauses(turns, pauses, duration, edges_only):
    keep = []
    cursor = 0
    for start, end in pauses:
        if cursor < start:
            keep.append((cursor, start))
        cursor = max(cursor, end)
    keep.append((cursor, duration))
    result = []
    for turn in turns:
        spans = [(max(turn["start"], a), min(turn["end"], b)) for a, b in keep
                 if max(turn["start"], a) < min(turn["end"], b)]
        # A room-tone match can shorten a turn's unsupported edges. Preserve
        # its continuous interior, which may contain distant or faint speech.
        if spans and edges_only:
            spans = [(spans[0][0], spans[-1][1])]
        result.extend({**turn, "start": a, "end": b} for a, b in spans)
    return result


def trim_speaker_pauses(turns, wav, room_candidates=(), local_pauses=()):
    """Trim short-clip turns inside sustained zero PCM or a stationary noise floor."""
    if not turns:
        return []
    with wave.open(str(wav), "rb") as pcm:
        rate = pcm.getframerate()
        block = rate // 100
        length = pcm.getnframes()
        frames = list(iter(lambda: pcm.readframes(block), b""))
    silent = [not frame.strip(b"\0") for frame in frames]
    rules = [(silent, 8, 0, False)]
    if len(frames) >= 20 and sum(silent) * 10 < len(frames):
        rules.extend(noise_pause_rules(frames, block))
    original = turns
    for mask, minimum, margin, edges_only in rules:
        pauses = []
        start = 0
        for active, run in groupby(mask):
            end = min(length, start + sum(1 for _ in run) * block)
            if active and end - start >= minimum * block:
                pauses.append(((start + margin * block) / rate, (end - margin * block) / rate))
            start = end
        turns = exclude_pauses(turns, pauses, length / rate, edges_only)
    if room_candidates:
        # Expand only where the independent PCM rules already cut the same
        # speaker's turn. A native onset or offset alone cannot seed a cut.
        seeds = {edge for turn in turns for edge in (turn["start"], turn["end"])
                 if any(t["speaker"] == turn["speaker"] and t["start"] < edge < t["end"]
                        for t in original)}
        pauses = sorted((a + .08, b - .08) for a, b in room_candidates
                        if any(a < edge < b for edge in seeds))
        if pauses:
            turns = exclude_pauses(turns, pauses, length / rate, False)
    # A local contrast dip may split a long solo turn only when that same
    # turn covers both verified speech shoulders, with no competing turn.
    cuts = []
    for a, b in local_pauses:
        left, right = a - .35, b + .35
        touching = [t for t in turns if t["start"] < right and left < t["end"]]
        if len(touching) == 1 and touching[0]["start"] <= left and right <= touching[0]["end"]:
            cuts.append((a + .08, b - .08))
    if cuts:
        turns = exclude_pauses(turns, sorted(cuts), length / rate, False)
    return turns


def job_dir(root, key):
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("invalid job id")
    folder = root / "jobs" / key
    if folder.resolve() != folder:
        raise ValueError("job must be stored inside the selected library")
    return folder


@contextmanager
def job_writer(root, key):
    folder = job_dir(root, key)
    folder.parent.mkdir(parents=True, exist_ok=True)
    path = folder.with_suffix(".lock")
    if path.resolve() != path:
        raise ValueError("invalid job lock")
    with closing(sqlite3.connect(path, timeout=10)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        yield folder


def checked_job(root, key):
    folder = job_dir(root, key)
    job = load(folder / "job.json")
    if job["id"] != key or job["status"] != "staged":
        raise ValueError("job has incomplete stages")
    if job["policy"].get("version", 1) >= 2:
        kind = job["source_type"]
        expected = {"media"}
        if kind == "document":
            expected.add("document")
        if kind in ("video", "audio"):
            expected.add("speech")
        if kind in ("video", "image"):
            expected.update(("ocr", "vision"))
        if kind == "video":
            expected.add("scenes")
        if job["policy"]["profile"] == "multimodal":
            expected.add("text")
            if kind == "video" and job["policy"]["version"] >= 3:
                expected.add("tracks")
            if kind in ("video", "image"):
                expected.update(("perception", "caption"))
            if kind in ("video", "audio"):
                expected.update(("sound", "speakers"))
        if set(job["stages"]) != expected:
            raise ValueError("incomplete evidence manifest")
    for name, stage in job["stages"].items():
        filename = name + (".sqlite" if name == "ocr" else ".json")
        if not name.isalpha() or stage["file"] != filename or digest(folder / filename) != stage["sha256"]:
            raise ValueError("stored evidence checksum mismatch")
    return folder, job


def verify_context_audio(clip, context, start_ms):
    with wave.open(str(clip), "rb") as excerpt, wave.open(str(context), "rb") as original:
        if any((w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getcomptype())
               != (16000, 1, 2, "NONE") for w in (excerpt, original)):
            raise ValueError("speaker context requires 16 kHz mono PCM16 WAV")
        offset = start_ms * 16
        remaining = excerpt.getnframes()
        if not remaining or offset < 0 or offset + remaining > original.getnframes():
            raise ValueError("excerpt outside speaker context")
        original.setpos(offset)
        while remaining:
            count = min(remaining, 65536)
            block = excerpt.readframes(count)
            if len(block) != 2 * count or block != original.readframes(count):
                raise ValueError("speaker context does not match excerpt PCM")
            remaining -= count
        return original.getnframes() / 16000


def ingest(exe, root, source, *args):
    source = Path(source).resolve(strict=True)
    sha = digest(source)
    device = os.environ.get("GOODQ_DEVICE", "cpu")
    app = digest(Path(exe))
    profile = os.environ.get("GOODQ_PROFILE", "multimodal")
    if profile not in ("core", "multimodal"):
        raise ValueError("unknown processing profile")
    context = None
    if args:
        if len(args) != 3 or args[0] != "--speaker-context" or profile != "multimodal":
            raise ValueError("expected multimodal ingest with --speaker-context ORIGINAL.wav START_MS")
        context = Path(args[1]).resolve(strict=True)
        start_ms = int(args[2])
        if start_ms < 0:
            raise ValueError("negative speaker context offset")
    asr = os.environ.get("GOODQ_ASR_VARIANT","medium")
    policy = {"application": app, "device": device, "profile":profile,
              "asr":asr,
              "speech_gate":os.environ.get("GOODQ_SPEECH_GATE","supported" if asr=="large_v3" else "vad"),
              "voice_exemplars":bool(os.environ.get("GOODQ_VOICE_MODEL")),"version": 3}
    if os.environ.get("GOODQ_VOICE_VERIFIER"):
        if not policy["voice_exemplars"]:
            raise ValueError("voice verification requires GOODQ_VOICE_MODEL")
        policy["voice_verifier"] = "ecapa_v1"
    if context is not None:
        policy["speaker_context"] = {"sha256": digest(context), "start_ms": start_ms}
    key = hashlib.sha256((sha + json.dumps(policy, sort_keys=True)).encode()).hexdigest()
    folder = job_dir(root, key)
    with job_writer(root, key):
        if folder.with_suffix(".removing").exists():
            raise ValueError("finish the pending removal before ingesting")
        folder.mkdir(exist_ok=True)
        state = folder / "job.json"
        job = load(state) if state.exists() else {
            "id": key, "source_sha": sha, "source": str(source), "policy": policy,
            "run": str(uuid.uuid4()), "stages": {}}
        if job.get("status") == "staged":
            checked_job(root, key)
            return {**job, "reused": True}
        job.update(status="running", source=str(source))
        job.pop("error", None)
        job.pop("failure_kind", None)
        atomic_json(state, job)

        def stage(name, extension, build):
            file = folder / f"{name}.{extension}"
            prior = job["stages"].get(name)
            if prior and file.is_file() and digest(file) == prior["sha256"]:
                return
            job["active"] = name
            atomic_json(state, job)
            print(f"{name}: processing", file=sys.stderr, flush=True)
            start = time.monotonic()
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                dst = Path(tmp) / file.name
                build(dst)
                os.replace(dst, file)
            job["stages"][name] = {"file": file.name, "sha256": digest(file),
                                   "seconds": round(time.monotonic() - start, 3)}
            atomic_json(state, job)

        def probe(out):
            with source.open("rb") as handle:
                is_pdf=handle.read(5)==b"%PDF-"
            if is_pdf:
                atomic_json(out,{"type":"document","format":{"duration":0},"streams":[]})
                return
            meta = json.loads(execute("ffprobe","-v","error","-show_entries",
                "format=format_name,start_time,duration:stream=index,codec_type,codec_name,time_base,start_time,duration,width,height",
                "-of","json",source))
            types={s["codec_type"] for s in meta["streams"]}
            if not types.intersection({"video","audio"}):
                raise ValueError("no supported media streams")
            meta["type"]="audio" if "video" not in types else "video"
            if meta["format"]["format_name"].endswith("_pipe") or meta["format"]["format_name"]=="image2":
                meta["type"]="image"
            meta["format"].setdefault("duration",0)
            atomic_json(out, meta)

        def audio_stage(out, kind):
            meta = load(folder / "media.json")
            audio = next((s for s in meta["streams"] if s["codec_type"] == "audio"), None)
            if audio is None:
                atomic_json(out, {"segments": [], "intervals":[], "status": "no_audio_stream"})
                return
            wav = out.parent / "audio.wav"
            execute("ffmpeg","-v","error","-nostdin","-i",source,"-map",f"0:{audio['index']}",
                    "-af","aresample="+("48000" if kind=="sound" else "16000")+":async=1","-ac","1","-c:a","pcm_s16le",wav)
            if kind == "speakers":
                model = Path(os.environ["GOODQ_DIAR_MODEL"]).resolve(strict=True)
                if digest(model) != "08456d9e22cd9a323c0364d98375f3746d6e68507ebb705cd46438c534c7a3a1":
                    raise ValueError("unrecognized diarization model")
                with wave.open(str(wav), "rb") as pcm:
                    duration = pcm.getnframes() / pcm.getframerate()
                diar_input = wav
                input_duration = duration
                offset = 0
                if context is not None:
                    diar_input = out.parent / "context.wav"
                    shutil.copyfile(context, diar_input)
                    if digest(diar_input) != policy["speaker_context"]["sha256"]:
                        raise ValueError("speaker context changed during ingest")
                    input_duration = verify_context_audio(wav, diar_input, start_ms)
                    offset = start_ms / 1000
                # Full attention is qualified for up to one minute of input on CPU.
                short_input = input_duration <= 60
                mode = ["--offline", "--onset", "0.45", "--min-duration-on", "0.24",
                        "--min-duration-off", "1.0", "--pad-onset", "0.06",
                        "--pad-offset", "0.12"] if short_input else []
                run_worker(os.environ["GOODQ_DIAR_BIN"], "diarize", diar_input, "--model", model,
                        "--device", "cpu", "--format", "json", "-o", out, *mode)
                # The diarizer's last analysis window can extend past the source.
                stream_duration = audio.get("duration")
                if stream_duration not in (None, "N/A"):
                    duration = min(duration, float(stream_duration))
                diarized = load(out)
                bounded = []
                for turn in diarized["segments"]:
                    start = max(0, turn["start"] - offset)
                    end = min(duration, turn["end"] - offset)
                    if start < end:
                        bounded.append({**turn, "start": start, "end": end})
                if short_input:
                    speech = load(folder / "speech.json")
                    bounded = trim_speaker_pauses(bounded, wav, speech.get("room_pause_candidates", []),
                                                  speech.get("local_room_pauses", []))
                diarized["segments"] = bounded
                atomic_json(out, diarized)
                if policy["voice_exemplars"]:
                    run_worker(os.environ["GOODQ_ASR_PYTHON"],"-I",Path(__file__).with_name("voice.py"),wav,out)
            else:
                inference(kind, wav, out)
            result = load(out)
            result.pop("file", None)
            result.update(stream=audio["index"], start=float(audio.get("start_time", 0)),
                          status="observed" if kind=="sound" or result["segments"] else "no_recognized_speech")
            atomic_json(out, result)

        try:
            stage("media","json",probe)
            meta=load(folder/"media.json")
            kind=meta["type"]
            if context is not None and not any(s["codec_type"] == "audio" for s in meta["streams"]):
                raise ValueError("speaker context requires an audio stream in the excerpt")
            job["source_type"]=kind
            visual=kind in ("video","image")
            if kind=="document":
                def document(out):
                    binary=os.environ.get("GOODQ_PDFTOTEXT","pdftotext")
                    text=execute(binary,"-enc","UTF-8","-layout",source,"-").decode("utf-8")
                    pages=text.split("\f")
                    if pages and not pages[-1].strip():
                        pages.pop()
                    atomic_json(out,{"pages":pages,"status":"text_extracted" if any(p.strip() for p in pages) else "no_text_layer"})
                stage("document","json",document)
            if kind in ("video","audio"):
                stage("speech","json",lambda out: audio_stage(out,"speech"))
            if visual:
                stage("ocr","sqlite",lambda out: execute(exe,"import",out,source))
                stage("vision","json",lambda out: inference("visual",folder/"ocr.sqlite",out))
            if visual and profile == "multimodal":
                stage("perception","json",lambda out: run_worker(os.environ["GOODQ_OCR_PYTHON"],"-I",
                    Path(__file__).with_name("perception.py"),folder/"ocr.sqlite",out))
                stage("caption","json",lambda out: inference("caption",folder/"ocr.sqlite",out))
            if kind in ("video","audio") and profile=="multimodal":
                stage("sound","json",lambda out: audio_stage(out,"sound"))
                stage("speakers","json",lambda out: audio_stage(out,"speakers"))
            if kind=="video":
                def scenes(out):
                    data=execute("ffmpeg","-v","error","-nostdin","-copyts","-i",source,"-map","0:v:0","-an",
                        "-vf","scale=192:-2,scdet=threshold=10,metadata=mode=print:key=lavfi.scd.time:file=-","-f","null","-").decode()
                    origin=float(meta["format"].get("start_time",0))
                    duration=float(meta["format"]["duration"])
                    cuts=[float(s.split("=")[1])-origin for s in data.splitlines() if s.startswith("lavfi.scd.time=")]
                    edges=[0.0,*sorted(set(t for t in cuts if 0<t<duration)),duration]
                    atomic_json(out,{"intervals":[{"start":a,"end":b} for a,b in zip(edges,edges[1:])],
                                     "producer":"ffmpeg scdet","threshold":10})
                stage("scenes","json",scenes)
                if profile=="multimodal":
                    from tracks import build as track_objects
                    stage("tracks","json",lambda out: atomic_json(out,track_objects(folder)))
            if profile=="multimodal":
                def text_index(out):
                    from catalog import observations
                    rows=[]
                    for id_,_,_,_,_,text,_ in observations(folder,job):
                        if text:
                            rows.append({"id":id_,"text":text})
                    inputs=out.parent/"inputs.json"
                    atomic_json(inputs,rows)
                    inference("text",inputs,out)
                stage("text","json",text_index)
            if digest(source) != sha:
                job["stages"].clear()
                raise ValueError("source changed during ingestion")
            job.update(status="staged", active=None)
            atomic_json(state, job)
        except Exception as exc:
            if not source.is_file() or digest(source) != sha:
                job["stages"].clear()
            job.update(status="failed", error=str(exc))
            if isinstance(exc, WorkerMemoryError):
                job["failure_kind"] = "worker_memory"
            atomic_json(state, job)
            raise
        return {**job, "reused": False}
