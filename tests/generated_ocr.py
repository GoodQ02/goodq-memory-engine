"""Create a shareable two-frame OCR test case from lavfi sources."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from ocr_slice import check, digest, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        source = folder / "overlay.mp4"
        run("ffmpeg", "-v", "error", "-nostdin",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=1.2",
            "-f", "lavfi", "-i", "color=black:s=480x240:r=10:d=1",
            "-map", "0:a", "-map", "1:v", "-vf",
            "drawtext=text=ORBIT:fontsize=48:fontcolor=white:x=120:y=100:enable='gte(t,0.7)'",
            "-c:a", "aac", "-c:v", "libx264", "-video_track_timescale", "1000", source)
        check(argparse.Namespace(cli=args.cli.resolve(), source=source, output=folder / "test",
                                 source_sha=digest(source.read_bytes()), ordinal=8, at_ms=850,
                                 pts=800, stream=1, time_base="1/1000",
                                 word="ORBIT", negative="invented phantom text"))


if __name__ == "__main__":
    main()
