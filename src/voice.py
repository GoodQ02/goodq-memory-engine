"""Extract one reviewable, non-overlapping voice exemplar per anonymous speaker."""
import hashlib
import json
import os
from pathlib import Path
import sys
import wave

import numpy as np
import sherpa_onnx


def exemplars(turns):
    edges = sorted({v for t in turns for v in (t["start"], t["end"])})
    spans = []
    for a,b in zip(edges,edges[1:]):
        speakers = {t["speaker"] for t in turns if t["start"] < b and t["end"] > a}
        if len(speakers) != 1:
            continue
        speaker = speakers.pop()
        if spans and spans[-1][0] == speaker and spans[-1][2] == a:
            spans[-1] = (speaker,spans[-1][1],b)
        else:
            spans.append((speaker,a,b))
    best = {}
    for speaker,a,b in sorted(spans,key=lambda v:v[2]-v[1],reverse=True):
        if b-a >= 1.5:
            best.setdefault(speaker,(a,min(b,a+8)))
    return best


def encode(wav, output):
    model = Path(os.environ["GOODQ_VOICE_MODEL"])
    if hashlib.sha256(model.read_bytes()).hexdigest() != "e9848563da86f263117134dfd7ad63c92355b37de492b55e325400c9d9c39012":
        raise ValueError("unrecognized voice model")
    settings = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(model),num_threads=2,provider="cpu")
    encoder = sherpa_onnx.SpeakerEmbeddingExtractor(settings)
    data = json.loads(output.read_text(encoding="utf-8"))
    data["voices"] = []
    with wave.open(str(wav),"rb") as pcm:
        if (pcm.getframerate(),pcm.getnchannels(),pcm.getsampwidth()) != (16000,1,2):
            raise ValueError("expected 16 kHz mono PCM")
        for speaker,(a,b) in exemplars(data["segments"]).items():
            pcm.setpos(round(a*16000))
            samples = np.frombuffer(pcm.readframes(round(b*16000)-pcm.tell()),dtype="<i2")
            stream = encoder.create_stream()
            stream.accept_waveform(16000,samples.astype(np.float32)/32768)
            stream.input_finished()
            if encoder.is_ready(stream):
                vec = np.asarray(encoder.compute(stream))
                norm = np.linalg.norm(vec)
                if np.isfinite(norm) and norm > 0:
                    data["voices"].append({"speaker":speaker,"start":a,"end":b,"vector":(vec/norm).tolist()})
    output.write_text(json.dumps(data,allow_nan=False),encoding="utf-8")


if __name__ == "__main__":
    encode(Path(sys.argv[1]),Path(sys.argv[2]))
