"""Build public A/B/C history controls and ingest them in a fresh GoodQ library.

Arguments: GOODQ_EXE FFMPEG COFFEE_PNG CHELSEA_PNG TEARS_OF_STEEL NEW_FOLDER
The FFmpeg build must include libfreetype and flite. Launch in the worker environment.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont, ImageOps


def run(args):
    args.out.mkdir()
    inputs = (args.coffee, args.cat)
    manifest = {}
    for tape, order, label in (
        ("A", (0, 1), "OAK ROOM | JUNE 1994"),
        ("B", (1, 0), "PINE ROOM | APRIL 1999"),
    ):
        cmd = [args.ffmpeg, "-nostdin", "-v", "error"]
        for i, index in enumerate(order):
            with Image.open(inputs[index]) as photo:
                base = Image.new("RGB", (640, 400), "black")
                base.paste(ImageOps.fit(photo.convert("RGB"), (640, 346)), (0, 54))
            font = ImageFont.truetype(str(args.font), 33)
            ImageDraw.Draw(base).text((12, 6), label, font=font, fill="white")
            path = args.out / f"{tape}{i}.png"
            base.save(path)
            cmd.extend(["-loop", "1", "-framerate", "25", "-t", "6", "-i", path])
        video = "[0:v][1:v]concat=n=2:v=1:a=0"
        audio = "anullsrc=r=16000:cl=mono"
        if tape == "A":
            audio = ("flite=text=We brought the camera. The dog stayed home. This copy was made in "
                     "March of two thousand one.:voice=slt,adelay=500,apad")
            # A local font filename keeps the filter independent of the drive and checkout path.
            (args.out / "overlay.ttf").write_bytes(args.font.read_bytes())
            video += (",drawtext=fontfile=overlay.ttf:text='MAPLE KEY':fontsize=38:fontcolor=white:"
                      "box=1:boxcolor=black:x=20:y=320:enable='between(n,65,72)'")
        subprocess.run(cmd + ["-f", "lavfi", "-i", audio, "-filter_complex", video+"[v]", "-map", "[v]",
                              "-map", "2:a", "-t", "12", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                              "-c:a", "aac", "-movflags", "+faststart", tape+".mp4"], cwd=args.out, check=True)
    subprocess.run([args.ffmpeg, "-nostdin", "-v", "error", "-ss", "44", "-i", args.film, "-t", "12",
                    "-map", "0:v:0", "-map", "0:a:0", "-vf", "scale=640:-2", "-c:v", "libx264", "-crf", "19",
                    "-c:a", "aac", "-movflags", "+faststart", args.out / "C.mp4"], check=True)
    for tape in "ABC":
        source = args.out / (tape + ".mp4")
        lib = args.out / "library"
        job = json.loads(subprocess.check_output([args.exe, "ingest", lib, source]))
        assert job["status"] == "staged" and not job["reused"]
        assert job["source_sha"] == hashlib.sha256(source.read_bytes()).hexdigest()
        subprocess.run([args.exe, "promote", lib, job["id"]], stdout=subprocess.DEVNULL, check=True)
        manifest[tape] = {"recording":job["id"], "sha256":job["source_sha"], "application":job["policy"]["application"]}
    (args.out / "builds.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("exe","ffmpeg","coffee","cat","film","out"):
        parser.add_argument(name,type=lambda s: Path(s).resolve())
    parser.add_argument("--font", type=Path, default=Path("C:/Windows/Fonts/arialbd.ttf"))
    run(parser.parse_args())
