"""Local model processes used by the staged recording importer and visual search."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys


def offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise RuntimeError("network disabled for local inference")


sys.addaudithook(offline)
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
LOCK = json.loads(Path(__file__).with_name("model-lock.json").read_text(encoding="utf-8"))
DEVICE = os.environ.get("GOODQ_DEVICE", "cpu")
if DEVICE not in ("cpu", "cuda"):
    raise ValueError("GOODQ_DEVICE must be cpu or cuda")


def model(key, variable):
    directory = Path(os.environ[variable]).resolve(strict=True)
    for name, expected in LOCK[key]["files"].items():
        h = hashlib.sha256()
        with (directory / name).open("rb") as data:
            for block in iter(lambda: data.read(4 << 20), b""):
                h.update(block)
        if h.hexdigest() != expected:
            raise ValueError(f"model fingerprint mismatch: {key}/{name}")
    return directory


def broadband_noise(audio):
    """Estimate spectral flatness on at most 256 evenly spaced 32 ms frames."""
    import numpy as np
    size = 512
    if len(audio) < size:
        return False
    offsets = np.linspace(0,len(audio)-size,min(256,len(audio)//size),dtype=int)
    frames = audio[offsets[:,None]+np.arange(size)]
    spectrum = abs(np.fft.rfft(frames*np.hanning(size)))[:,2:]**2
    power = spectrum.mean(axis=1)
    flatness = np.exp(np.log(spectrum+1e-18).mean(axis=1)) / (power+1e-18)
    return bool(np.mean((flatness > 0.4) & (power > 1e-7)) > 0.5)


def supported_speech(path, engine):
    import subprocess
    import tempfile
    from faster_whisper.audio import decode_audio
    from faster_whisper.vad import get_speech_timestamps, VadOptions
    audio = decode_audio(str(path))
    spans = get_speech_timestamps(audio,VadOptions(threshold=0.25,min_silence_duration_ms=400,speech_pad_ms=350))
    filtered = False
    if not spans:
        return [], "und", filtered
    if broadband_noise(audio):
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp)/"clean.wav"
            subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(path),"-af","afftdn=nr=10:nf=-35:tn=1",
                            "-c:a","pcm_s16le",str(clean)],check=True)
            audio = decode_audio(str(clean))
        filtered = True
    segments, info = engine.transcribe(audio, beam_size=5, temperature=0.0, vad_filter=False,
                                       condition_on_previous_text=False, word_timestamps=True)
    supported = []
    i = 0
    for segment in segments:
        while i < len(spans) and spans[i]["end"] <= segment.start*16000:
            i += 1
        if i < len(spans) and spans[i]["start"] < segment.end*16000:
            supported.append((segment, "voice_activity"))
        elif 0 < i < len(spans):
            # A quiet line can fall between detected voices. Only use the decoder's
            # evidence within one Whisper context window of confirmed speech.
            gap = min(segment.start - spans[i-1]["end"]/16000,
                      spans[i]["start"]/16000 - segment.end)
            if gap <= 30 and segment.no_speech_prob < 0.2 and segment.avg_logprob >= -1.0:
                supported.append((segment, "decoder_between_voices"))
    return supported, info.language, filtered


def local_contrast_gaps(frames):
    """Locate sustained dips in the 200–500 Hz band below both nearby shoulders."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view

    spectrum = np.fft.rfft(frames * np.hanning(160), axis=1)
    power = (abs(spectrum[:, 2:6]) ** 2).sum(axis=1)
    smooth = np.median(sliding_window_view(np.pad(power, 2, mode="edge"), 5), axis=1)
    windows = sliding_window_view(np.pad(smooth, 200, mode="edge"), 201)
    shoulder = np.quantile(windows, .85, axis=1)
    low = smooth * 16 < np.minimum(shoulder[:len(frames)], shoulder[200:])
    edges = np.flatnonzero(np.diff(np.r_[False, low, False]))
    return [(int(a), int(b)) for a, b in zip(edges[::2], edges[1::2])
            if 60 <= b - a <= 150 and a >= 35 and b + 35 <= len(frames)]


def room_pause_candidates(path, segments):
    """Verify short dips in colored room noise using the worker's local speech detector."""
    import wave
    import numpy as np
    from faster_whisper.vad import get_vad_model

    with wave.open(str(path), "rb") as pcm:
        if (pcm.getnchannels(), pcm.getsampwidth(), pcm.getframerate()) != (1, 2, 16000):
            return [], []
        if not 8000 <= pcm.getnframes() <= 960000:
            return [], []
        audio = np.frombuffer(pcm.readframes(pcm.getnframes()), "<i2").astype(np.float32) / 32768
    frames = audio[:len(audio) // 160 * 160].astype(np.float64).reshape(-1, 160)
    power = (frames ** 2).mean(axis=1)
    floor, quiet_limit, foreground = np.quantile(power, [.1, .2, .9])
    if floor <= 0 or np.count_nonzero(power == 0) * 10 >= len(frames):
        return [], []
    quiet = frames[power <= quiet_limit]
    energy = (quiet[:, :-1] ** 2).sum()
    if not energy or (quiet[:, 1:] * quiet[:, :-1]).sum() < .5 * energy:
        return [], []

    def peak(samples):
        scaled = samples * (.035 / max(np.sqrt(np.mean(samples ** 2)), 1e-9))
        padded = np.pad(np.clip(scaled, -1, 1), (0, -len(samples) % 512))
        return float(get_vad_model()(padded).max())

    def quiet_contexts(a, b, threshold):
        passage = audio[a * 160:b * 160]
        inner = passage[640:-640]
        if peak(inner) >= .2 or peak(inner[::-1]) >= threshold:
            return False
        # Shorter windows give a faint voice inside a gap its own veto.
        last = max(0, len(inner) - 6144)
        starts = sorted({*range(0, last, 2048), last})
        windows = [passage, *(inner[i:i + 6144] for i in starts)]
        return all(peak(part) < threshold and peak(part[::-1]) < threshold for part in windows)

    if foreground < 100 * floor:
        words = [w for segment in segments for w in segment["words"] if w["probability"] >= .7]
        local = []
        for a, b in local_contrast_gaps(frames):
            if any(w["start"] < b / 100 and w["end"] > a / 100 for w in words):
                continue
            left = audio[(a - 35) * 160:a * 160]
            right = audio[b * 160:(b + 35) * 160]
            if quiet_contexts(a, b, .35) and peak(left) >= .7 and peak(right) >= .7:
                local.append([a / 100, b / 100])
        return [], local

    mid = frames.reshape(len(frames), 40, 4).mean(axis=2)
    bands = np.stack((power, (np.diff(frames) ** 2).mean(axis=1), (np.diff(mid) ** 2).mean(axis=1)))
    floors = np.quantile(bands, .15, axis=1, keepdims=True)
    loud = (bands > 8 * np.maximum(floors, 1e-16)).sum(axis=0) >= 2
    low = np.convolve(loud, np.ones(5, dtype=int), "same") < 4
    edges = np.flatnonzero(np.diff(np.r_[False, low, False])).tolist()
    gaps = [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= 10]
    # Also test gaps interrupted by a short transient. A faint voice inside
    # the combined interval can veto it independently of either quiet side.
    proposals = gaps + [(a, d) for (a, b), (c, d) in zip(gaps, gaps[1:]) if c - b <= 32]

    accepted = []
    for a, b in sorted(set(proposals)):
        if not (30 <= b - a <= 150 and 4 <= a and b <= len(frames) - 4):
            continue
        if quiet_contexts(a, b, .5):
            accepted.append([a / 100, b / 100])
    return accepted, []


def speech(path):
    import faster_whisper
    import ctranslate2
    key = "faster_whisper_" + os.environ.get("GOODQ_ASR_VARIANT","medium")
    if key not in ("faster_whisper_medium","faster_whisper_large_v3"):
        raise ValueError("unsupported ASR variant")
    root = model(key, "GOODQ_ASR_MODEL")
    compute = "int8_float16" if DEVICE == "cuda" else "int8"
    engine = faster_whisper.WhisperModel(str(root), device=DEVICE, compute_type=compute,
                                         cpu_threads=6, local_files_only=True)
    gate=os.environ.get("GOODQ_SPEECH_GATE","supported" if key=="faster_whisper_large_v3" else "vad")
    filtered=False
    if gate=="supported":
        segments,language,filtered=supported_speech(path,engine)
    elif gate in ("vad","continuous"):
        segments,info=engine.transcribe(str(path),beam_size=5,vad_filter=gate=="vad",word_timestamps=True)
        segments=((s,gate) for s in segments)
        language=info.language
    else:
        raise ValueError("unknown speech gate")
    turns = [{"start": s.start, "end": s.end, "text": s.text.strip(),
              "avg_logprob": s.avg_logprob, "no_speech_prob": s.no_speech_prob, "support":support,
              "words": [{"start": w.start, "end": w.end, "word": w.word, "probability": w.probability}
                        for w in s.words or []]} for s,support in segments if s.text.strip()]
    candidates, local = ([], [])
    if os.environ.get("GOODQ_PROFILE", "multimodal") == "multimodal":
        candidates, local = room_pause_candidates(path, turns)
    return {"segments": turns, "room_pause_candidates": candidates,
            "local_room_pauses": local,
            "language": language, "device": DEVICE, "compute": compute,"gate":gate,
            "broadband_denoised":filtered,
            "revision": LOCK[key]["revision"],
            "runtime": [faster_whisper.__version__, ctranslate2.__version__]}


def projected_vector(output):
    import torch
    # Transformers 5 returns the projected features in the pooled output.
    tensor = getattr(output, "pooler_output", output)
    return torch.nn.functional.normalize(tensor.float(), dim=-1).cpu().tolist()


def visual(path, query=False):
    import io
    from PIL import Image
    import torch
    import transformers
    from transformers import CLIPModel, CLIPProcessor
    torch.set_num_threads(4)
    directory = model("clip_vit", "GOODQ_CLIP_MODEL")
    processor = CLIPProcessor.from_pretrained(directory, local_files_only=True)
    net = CLIPModel.from_pretrained(directory, local_files_only=True, use_safetensors=False).eval().to(DEVICE)
    def encode(**kwargs):
        batch = processor(return_tensors="pt", **kwargs).to(DEVICE)
        method = net.get_text_features if query else net.get_image_features
        with torch.inference_mode():
            return projected_vector(method(**batch))
    if query:
        return encode(text=[str(path)], truncation=True)[0]
    rows = []
    with sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True) as db:
        cursor = db.execute("SELECT id,png FROM frames ORDER BY id")
        while batch := cursor.fetchmany(4):
            features = encode(images=[Image.open(io.BytesIO(png)).convert("RGB") for _, png in batch])
            rows.extend({"frame_id": i, "vector": v} for (i, _), v in zip(batch, features, strict=True))
    return {"frames": rows, "revision": LOCK["clip_vit"]["revision"], "device": DEVICE,
            "runtime": [torch.__version__, transformers.__version__]}


def captions(path):
    import io
    from PIL import Image
    root = model("blip_caption","GOODQ_CAPTION_MODEL")
    net = None
    result = []
    with sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True) as db:
        for idx,png in db.execute("SELECT id,png FROM frames ORDER BY id"):
            image = Image.open(io.BytesIO(png)).convert("RGB")
            extrema = image.getextrema()
            if max(hi for _,hi in extrema) < 12 or all(lo == hi for lo,hi in extrema):
                continue
            if net is None:
                import torch
                from transformers import BlipProcessor, BlipForConditionalGeneration
                torch.set_num_threads(4)
                processor = BlipProcessor.from_pretrained(root,local_files_only=True)
                net = BlipForConditionalGeneration.from_pretrained(root,local_files_only=True,use_safetensors=False).eval().to(DEVICE)
            with torch.inference_mode():
                args = processor(images=image,return_tensors="pt").to(DEVICE)
                tokens = net.generate(**args,max_new_tokens=32,do_sample=False)
            result.append({"frame_id":idx,"text":processor.decode(tokens[0],skip_special_tokens=True)})
    return {"observations":result,"revision":LOCK["blip_caption"]["revision"],"device":DEVICE}


def sounds(path, query=False):
    import wave
    import numpy as np
    import torch
    from transformers import ClapModel, ClapProcessor
    torch.set_num_threads(4)
    root = model("clap_audio","GOODQ_SOUND_MODEL")
    processor = ClapProcessor.from_pretrained(root,local_files_only=True)
    net = ClapModel.from_pretrained(root,local_files_only=True,use_safetensors=False).eval().to(DEVICE)
    with torch.inference_mode():
        if query:
            tokens = processor(text=[str(path)],padding=True,return_tensors="pt").to(DEVICE)
            return projected_vector(net.get_text_features(**tokens))[0]
        chunks = []
        with wave.open(str(path),"rb") as wav:
            rate = wav.getframerate()
            if (rate,wav.getnchannels(),wav.getsampwidth()) != (48000,1,2):
                raise ValueError("expected 48 kHz mono PCM")
            while raw := wav.readframes(rate*10):
                samples = np.frombuffer(raw,dtype="<i2").astype(np.float32)/32768
                end = wav.tell()/rate
                inputs = processor.feature_extractor([samples],sampling_rate=rate,return_tensors="pt").to(DEVICE)
                chunks.append({"start":end-len(samples)/rate,"end":end,"rms":float(np.sqrt(np.mean(samples**2))),
                               "vector":projected_vector(net.get_audio_features(**inputs))[0]})
    return {"intervals":chunks,"revision":LOCK["clap_audio"]["revision"],"device":DEVICE}


def texts(path):
    import torch
    from transformers import AutoTokenizer,AutoModel
    torch.set_num_threads(4)
    root=model("sentence_transformer","GOODQ_TEXT_MODEL")
    tokenizer=AutoTokenizer.from_pretrained(root,local_files_only=True)
    encoder=AutoModel.from_pretrained(root,local_files_only=True,use_safetensors=True).eval().to(DEVICE)
    rows=json.loads(Path(path).read_text(encoding="utf-8"))
    with torch.inference_mode():
        for i in range(0,len(rows),32):
            batch=rows[i:i+32]
            tokens=tokenizer([item["text"] for item in batch],padding=True,truncation=True,
                             max_length=256,return_tensors="pt").to(DEVICE)
            hidden=encoder(**tokens).last_hidden_state
            mask=tokens.attention_mask.unsqueeze(-1)
            vectors=torch.nn.functional.normalize((hidden*mask).sum(1)/mask.sum(1).clamp_min(1),dim=-1)
            for row,vec in zip(batch,vectors.cpu().tolist(),strict=True):
                row["vector"]=vec
    return {"items":rows,"revision":LOCK["sentence_transformer"]["revision"]}


if __name__ == "__main__":
    operation, source, output = sys.argv[1:]
    handlers = {"speech":speech,"visual":visual,"query":lambda q:visual(q,True),
                "caption":captions,"sound":sounds,"sound-query":lambda q:sounds(q,True),"text":texts}
    result = handlers[operation](source)
    Path(output).write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8")
