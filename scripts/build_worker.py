"""Create one relocatable inference worker using local Windows CPython wheels."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

from build_bundle import install_python

PACKAGES = {
    "ocr": ["paddleocr==3.7.0", "paddlex==3.7.2", "onnxruntime==1.23.2",
            "opencv-contrib-python==4.10.0.84", "numpy==1.26.4"],
    "asr": ["faster-whisper==1.2.1", "ctranslate2==4.8.1", "sherpa-onnx==2.0.3"],
    "vision": ["torch==2.5.1+cu121", "transformers==4.43.3", "numpy==1.26.4",
               "Pillow==12.0.0", "scipy==1.15.3"],
}


def build(args):
    if sys.version_info[:2] != (3, 10) or sys.platform != "win32" or sys.maxsize <= 2**32:
        raise ValueError("Run the builder with 64-bit CPython 3.10 on Windows")
    out = args.out.resolve()
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "worker"
        install_python(args.python_zip, args.sqlite_zip, folder)
        site = folder / "Lib" / "site-packages"
        links = [arg for path in args.wheels for arg in ("--find-links", str(path.resolve(strict=True)))]
        subprocess.run([sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check", "install",
                        "--no-index", "--only-binary=:all:", "--ignore-installed", "--no-compile",
                        *links, "--target", str(site), *PACKAGES[args.kind]], check=True)
        (folder / "python310._pth").write_text("python310.zip\n.\nLib/site-packages\nimport site\n",
                                              encoding="ascii")
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=PACKAGES)
    parser.add_argument("--python-zip", type=Path, required=True)
    parser.add_argument("--sqlite-zip", type=Path, required=True)
    parser.add_argument("--wheels", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args())
