# Offline model sources

Use these upstream sources to prepare local model directories. Revisions and file digests for inference models are recorded in `src/model-lock.json`, `src/ocr_worker.py`, `src/voice.py` and `src/staging.py`. Review each source's license and attribution when assembling a distributable model pack. The application bundle builder includes no model weights.

| Component | Source |
| --- | --- |
| OCR detector and recognizer | [PP-OCRv6 medium detection](https://huggingface.co/PaddlePaddle/PP-OCRv6_medium_det_onnx/tree/61323801669c338b7891481ec7bac61ce31b576a) and [recognition](https://huggingface.co/PaddlePaddle/PP-OCRv6_medium_rec_onnx/tree/50c7eacafc52fa7bcf4194e8cd08e46f8558504b) |
| Speech to text | [faster-whisper medium](https://huggingface.co/Systran/faster-whisper-medium/tree/08e178d48790749d25932bbc082711ddcfdfbc4f) and [faster-whisper large-v3](https://huggingface.co/Systran/faster-whisper-large-v3/tree/edaa852ec7e145841d8ffdb056a99866b5f0a478) |
| Visual embeddings | [LAION CLIP ViT-L/14 DataComp.XL](https://huggingface.co/laion/CLIP-ViT-L-14-DataComp.XL-s13B-b90K/tree/84c9828e63dc9a9351d1fe637c346d4c1c4db341) |
| Captions | [Salesforce BLIP image captioning](https://huggingface.co/Salesforce/blip-image-captioning-base/tree/82a37760796d32b1411fe092ab5d4e227313294b) |
| Audio embeddings | [LAION CLAP HTSAT unfused](https://huggingface.co/laion/clap-htsat-unfused/tree/8fa0f1c6d0433df6e97c127f64b2a1d6c0dcda8a) |
| Text embeddings | [Sentence Transformers all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/8b3219a92973c328a8e22fadcfa821b5dc75636a) |
| Object detection, face detection and face embeddings | [OpenCV Zoo models](https://github.com/opencv/opencv_zoo/tree/47534e27c9851bb1128ccc0102f1145e27f23f98/models) |
| Anonymous speaker turns | [NVIDIA Nemotron-3-Diarization](https://huggingface.co/nvidia/Nemotron-3-Diarization/tree/f667ed73aee57d40cc39428eb768b4fd87a0a29e) and [NeMo-Speech.cpp 0.3.0](https://github.com/NVIDIA/NeMo-Speech.cpp/tree/v0.3.0) |
| Voice exemplars | [WeSpeaker](https://github.com/wenet-e2e/wespeaker) and [sherpa-onnx speaker model releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models) |
