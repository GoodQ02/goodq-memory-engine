"""Extract one reviewable, non-overlapping voice exemplar per anonymous speaker."""
import hashlib
import json
import os
from pathlib import Path
import sys
import wave

import numpy as np
import sherpa_onnx


def load_verifier(path):
    import onnxruntime as ort
    graph = Path(path).read_bytes()
    if hashlib.sha256(graph).hexdigest() != "5bf9b97b47947ceb3afd70955d25af90880e384c17b05490fc7446df31b55d67":
        raise ValueError("unrecognized voice verification model")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    return ort.InferenceSession(graph, sess_options=options, providers=["CPUExecutionProvider"])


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
    selected = {}
    for speaker,a,b in sorted(spans,key=lambda v:v[2]-v[1],reverse=True):
        if b-a < 1.5:
            continue
        windows = selected.setdefault(speaker, [])
        if len(windows) < 3:
            windows.append((a,min(b,a+8)))
    return selected


def encode(wav, output):
    model = Path(os.environ["GOODQ_VOICE_MODEL"])
    if hashlib.sha256(model.read_bytes()).hexdigest() != "e9848563da86f263117134dfd7ad63c92355b37de492b55e325400c9d9c39012":
        raise ValueError("unrecognized voice model")
    settings = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(model),num_threads=2,provider="cpu")
    encoder = sherpa_onnx.SpeakerEmbeddingExtractor(settings)
    verification_model = os.environ.get("GOODQ_VOICE_VERIFIER")
    verifier = load_verifier(verification_model) if verification_model else None
    data = json.loads(output.read_text(encoding="utf-8"))
    data["voices"] = []
    with wave.open(str(wav),"rb") as pcm:
        if (pcm.getframerate(),pcm.getnchannels(),pcm.getsampwidth()) != (16000,1,2):
            raise ValueError("expected 16 kHz mono PCM")
        for speaker,windows in exemplars(data["segments"]).items():
            stream = encoder.create_stream()
            passages = []
            for start,end in sorted(windows):
                pcm.setpos(round(start*16000))
                samples = np.frombuffer(pcm.readframes(round(end*16000)-pcm.tell()),dtype="<i2")
                passage = samples.astype(np.float32)/32768
                stream.accept_waveform(16000,passage)
                if verifier is not None:
                    passages.append(passage)
            stream.input_finished()
            if encoder.is_ready(stream):
                vec = np.asarray(encoder.compute(stream))
                norm = np.linalg.norm(vec)
                if np.isfinite(norm) and norm > 0:
                    a,b = windows[0]
                    item = {"speaker":speaker, "start":a, "end":b,
                            "source_spans":sorted(windows), "vector":(vec/norm).tolist()}
                    if verifier is not None:
                        waveform = np.concatenate(passages).reshape(1,-1)
                        check = verifier.run(["embedding"], {"pcm":waveform})[0].reshape(-1)
                        magnitude = np.linalg.norm(check)
                        if check.size != 192 or not np.isfinite(magnitude) or magnitude <= 0:
                            raise ValueError("invalid voice verification vector")
                        item["ecapa_v1"] = (check/magnitude).tolist()
                    data["voices"].append(item)
    output.write_text(json.dumps(data,allow_nan=False),encoding="utf-8")


if __name__ == "__main__":
    encode(Path(sys.argv[1]),Path(sys.argv[2]))
