"""Pinned offline CPU inference. One loaded detector/recognizer serves the batch."""
import hashlib
import json
import math
import os
from importlib.metadata import version
from pathlib import Path
import sys


def block_network(event, _):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise RuntimeError("network access disabled for OCR")


sys.addaudithook(block_network)
os.environ.update(PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",
                  PADDLE_PDX_DISABLE_DEVICE_FALLBACK="True",
                  HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
from paddleocr import PaddleOCR

# Detector and recognizer ONNX graphs, native preprocessing and decoding metadata.
MODELS = {
    "det": ("61323801669c338b7891481ec7bac61ce31b576a", {
        "inference.onnx": "eb13b44b25bb36f89528b68720af8a61d9cf381176107f465db1757b65d086e1",
        "inference.yml": "7298d5ead546584af2504d03355f881ac7a7bc0eb1e282d3e159277c1d0af871",
        "inference.json": "0f1a7ec35da36173529c7a60238b7f7919e3831929c3f700ad90ad4896adecd5"}),
    "rec": ("50c7eacafc52fa7bcf4194e8cd08e46f8558504b", {
        "inference.onnx": "9c09abf0957f7968c7586464b7397b84ad2387a0497a351af40e9acc71b673ba",
        "inference.yml": "991b700facf5b50a7de193468207d5f4255b538dde0d312ae3b7c7a9b6873129",
        "inference.json": "0b2e25e990bd072f1bf77d59d67d508bce6c4bd44af6624e0fb27d6da2cd00e8"}),
}


def main(folder):
    import onnxruntime
    versions = {"paddleocr": version("paddleocr"), "paddlex": version("paddlex"),
                "onnxruntime": onnxruntime.__version__}
    if list(versions.values()) != ["3.7.0", "3.7.2", "1.23.2"]:
        raise ValueError(f"unexpected OCR runtime {versions}")
    paths = {}
    for role, (_, files) in MODELS.items():
        path = Path(os.environ["GOODQ_OCR_" + role.upper()]).resolve(strict=True)
        for name, expected in files.items():
            if hashlib.sha256((path / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f"unexpected model file {role}/{name}")
        paths[role] = str(path)
    ocr = PaddleOCR(text_detection_model_name="PP-OCRv6_medium_det",
                    text_recognition_model_name="PP-OCRv6_medium_rec",
                    text_detection_model_dir=paths["det"], text_recognition_model_dir=paths["rec"],
                    use_doc_orientation_classify=False, use_doc_unwarping=False,
                    use_textline_orientation=False, engine="onnxruntime", device="cpu")
    try:
        pipeline = ocr.paddlex_pipeline
        for model in (pipeline.text_det_model, pipeline.text_rec_model):
            if model.runner.session.get_providers() != ["CPUExecutionProvider"]:
                raise RuntimeError("unexpected OCR execution provider")
        results = {}
        for path in folder.glob("*.png"):
            result, = ocr.predict(str(path))
            raw = result.json["res"]
            regions = []
            for text, box, score in zip(raw["rec_texts"], raw["rec_boxes"],
                                        raw["rec_scores"], strict=True):
                if not isinstance(text, str) or not math.isfinite(score) or not 0 <= score <= 1:
                    raise ValueError("invalid OCR region")
                regions.append({"text": text, "bbox": box, "score": score})
            results[path.stem] = regions
        receipt = {"profile": {"models": {k: v[0] for k, v in MODELS.items()},
                               "versions": versions, "provider": "CPUExecutionProvider"},
                   "frames": results}
        (folder / "ocr.json").write_text(json.dumps(receipt, allow_nan=False), encoding="utf-8")
    finally:
        ocr.close()


main(Path(sys.argv[1]))
