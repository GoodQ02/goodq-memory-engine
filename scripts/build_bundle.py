"""Assemble a Windows reader and CLI from previously obtained local archives."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile


def extract(path, destination, expected, skip_root=False):
    with path.open("rb") as stream:
        if hashlib.sha256(stream.read()).hexdigest() != expected:
            raise ValueError(f"Archive digest mismatch for {path.name}")
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            parts = Path(member.filename).parts[int(skip_root):]
            if not parts or member.is_dir():
                continue
            target = destination.joinpath(*parts).resolve()
            if not target.is_relative_to(destination):
                raise ValueError("Invalid archive member")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)


PYTHON_ARCHIVES = {
    "3.10": "608619f8619075629c9c69f361352a0da6ed7e62f83a0e19c63e0ea32eb7629d",
    "3.13": "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38",
    "3.14": "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159",
}


def install_python(python_zip, sqlite_zip, folder, version="3.10"):
    extract(python_zip, folder, PYTHON_ARCHIVES[version])
    # The embedded CPython archive carries an older SQLite DLL.
    with sqlite_zip.open("rb") as stream:
        if hashlib.sha3_256(stream.read()).hexdigest() != "c2d09c8babb9399277055c057c97a53f1ffd7c5f11d0c1f2118ffdfa39f2daa4":
            raise ValueError("SQLite archive digest mismatch")
        with zipfile.ZipFile(stream) as archive:
            (folder / "sqlite3.dll").write_bytes(archive.read("sqlite3.dll"))
    subprocess.run([folder / "python.exe", "-I", "-c",
                    "import sqlite3; assert sqlite3.sqlite_version_info == (3,54,1); "
                    "sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE words USING fts5(text)')"],
                   check=True)


def include_crate_notices(folder):
    repo = Path(__file__).resolve().parents[1]
    metadata = json.loads(subprocess.check_output(
        ["cargo", "metadata", "--locked", "--offline", "--filter-platform",
         "x86_64-pc-windows-msvc", "--format-version", "1"], cwd=repo))
    for package in metadata["packages"]:
        if package["id"] in metadata["workspace_members"]:
            continue
        source = Path(package["manifest_path"]).parent
        notices = [p for p in source.iterdir() if p.is_file() and
                   p.name.upper().startswith(("LICENSE", "LICENCE", "NOTICE", "COPYING"))]
        if not notices:
            raise ValueError(f"Missing license for {package['name']}")
        destination = folder / "licenses" / f"{package['name']}-{package['version']}"
        destination.mkdir(parents=True)
        for path in notices:
            shutil.copyfile(path, destination / path.name)


def build(args):
    out = args.out.resolve()
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "GoodQ"
        folder.mkdir()
        for name in ("README.md", "QUALIFICATION.md", "PARITY.md", "MODELS.md", "LICENSE"):
            shutil.copyfile(Path(__file__).resolve().parents[1] / name, folder / name)
        shutil.copyfile(args.exe, folder / "goodq.exe")
        include_crate_notices(folder)
        install_python(args.python_zip, args.sqlite_zip, folder / "runtime")
        extract(args.ffmpeg_zip, folder / "ffmpeg", "8d252cb9d6fc0d206c7d02128d822a1b62007943f44d85e4f8a8d19b305465e9", True)
        files = {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in sorted(folder.rglob("*")) if p.is_file()}
        (folder / "SHA256.json").write_text(json.dumps(files, indent=2), encoding="utf-8")
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("exe", "python-zip", "sqlite-zip", "ffmpeg-zip", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    build(parser.parse_args())
