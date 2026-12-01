"""Create one relocatable inference worker using local Windows CPython wheels."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

from build_bundle import install_python

WORKER_PYTHON = {"ocr": "3.13", "asr": "3.10", "vision": "3.14"}
ASR_PACKAGES = ["faster-whisper==1.2.1", "ctranslate2==4.8.1", "sherpa-onnx==2.0.3"]


def build(args):
    version = WORKER_PYTHON[args.kind]
    if f"{sys.version_info.major}.{sys.version_info.minor}" != version or sys.platform != "win32" or sys.maxsize <= 2**32:
        raise ValueError(f"Build {args.kind} with 64-bit CPython {version} on Windows")
    out = args.out.resolve()
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "worker"
        install_python(args.python_zip, args.sqlite_zip, folder, version)
        site = folder / "Lib" / "site-packages"
        links = [arg for path in args.wheels for arg in ("--find-links", str(path.resolve(strict=True)))]
        packages = ASR_PACKAGES if args.kind == "asr" else [
            "--require-hashes", "-r", str(Path(__file__).resolve().with_name(f"{args.kind}-requirements.txt"))]
        subprocess.run([sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check", "install",
                        "--no-index", "--only-binary=:all:", "--ignore-installed", "--no-compile",
                        *links, "--target", str(site), *packages], check=True)
        stem = "python" + version.replace(".", "")
        (folder / f"{stem}._pth").write_text(f"{stem}.zip\n.\nLib/site-packages\nimport site\n", encoding="ascii")
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=WORKER_PYTHON)
    parser.add_argument("--python-zip", type=Path, required=True)
    parser.add_argument("--sqlite-zip", type=Path, required=True)
    parser.add_argument("--wheels", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args())
