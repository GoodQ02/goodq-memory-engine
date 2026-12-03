"""Export the pinned SpeechBrain ECAPA model for the offline Windows ASR worker.

Conversion environment: Python 3.10, torch 2.5.1, speechbrain 1.0.3 and onnx
1.17.0. Run with a local model snapshot and a new output file. The application
checks the complete exported graph before loading it into ONNX Runtime.
"""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
import torch
from torch.nn import functional as F
from speechbrain.inference.speaker import SpeakerRecognition


FILES = {
    "classifier.ckpt": "fd9e3634fe68bd0a427c95e354c0c677374f62b3f434e45b78599950d860d535",
    "embedding_model.ckpt": "0575cb64845e6b9a10db9bcb74d5ac32b326b8dc90352671d345e2ee3d0126a2",
    "hyperparams.yaml": "6f78854fa04ba59e761437b76a2575d3aba5e5016de3e9b69f0c9a5077fb1a41",
    "label_encoder.ckpt": "e13c3a167bb4112685670ee896d20e2b565af16b3a4ceeaa8689fa4d22adb8b9",
    "mean_var_norm_emb.ckpt": "cd70225b05b37be64fc5a95e24395d804231d43f74b2e1e5a513db7b69b34c33",
}
GRAPH_SHA256 = "5bf9b97b47947ceb3afd70955d25af90880e384c17b05490fc7446df31b55d67"


class WaveformEncoder(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        features = model.mods.compute_features
        self.banks = features.compute_fbanks
        self.encoder = model.mods.embedding_model
        ft = features.compute_STFT
        self.n = ft.n_fft
        self.hop = ft.hop_length
        self.padding = ft.pad_mode
        assert ft.center and not ft.normalized_stft and ft.onesided
        window = ft.window
        window = F.pad(window, ((self.n-window.numel())//2, (self.n-window.numel()+1)//2))
        # Windowed Fourier filters express the pinned real-input STFT using
        # operators supported by the existing ONNX Runtime CPU worker.
        fourier = torch.fft.rfft(torch.eye(self.n)).T
        self.register_buffer("cos", (fourier.real*window).unsqueeze(1).contiguous())
        self.register_buffer("sin", (fourier.imag*window).unsqueeze(1).contiguous())

    def forward(self, x):
        x = F.pad(x.unsqueeze(1), (self.n//2,self.n//2), mode=self.padding)
        a = F.conv1d(x,self.cos,stride=self.hop)
        b = F.conv1d(x,self.sin,stride=self.hop)
        f = self.banks((a*a+b*b).transpose(1,2))
        v = self.encoder(f-f.mean(dim=1,keepdim=True))
        return F.normalize(v.reshape(1,-1),dim=1)


def export(snapshot, output):
    torch.set_num_threads(2)
    with tempfile.TemporaryDirectory() as tmp, torch.inference_mode():
        work = Path(tmp)
        source = work/"source"
        source.mkdir()
        for name, digest in FILES.items():
            blob = (snapshot/name).read_bytes()
            if hashlib.sha256(blob).hexdigest() != digest:
                raise ValueError(f"Unexpected model file: {name}")
            (source/name).write_bytes(blob)
        model = SpeakerRecognition.from_hparams(source=str(source), savedir=str(work/"cache"),
                    overrides={"pretrained_path":str(source)}, run_opts={"device":"cpu"})
        net = WaveformEncoder(model).eval()
        torch.manual_seed(271828)
        x = torch.randn(1,32000)
        oracle = F.normalize(model.encode_batch(x).reshape(1,-1),dim=1)
        if (oracle*net(x)).sum().item() < .99999:
            raise ValueError("Waveform encoder disagrees with the source model")
        graph = work/"ecapa-waveform.onnx"
        torch.onnx.export(net,x,graph,opset_version=17,input_names=["pcm"],output_names=["embedding"],
                          dynamic_axes={"pcm":{1:"samples"}},do_constant_folding=True)
        data = graph.read_bytes()
        if hashlib.sha256(data).hexdigest() != GRAPH_SHA256:
            raise ValueError("Export differs from the qualified ONNX graph")
        with output.open("xb") as fp:
            fp.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    export(args.snapshot,args.output)
