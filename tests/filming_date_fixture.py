"""Generate an original CC0 test recording with conflicting June 1994 dates.

Requires FFmpeg with Flite, drawtext and libx264. No external media inputs.
"""
from pathlib import Path
import subprocess
import sys


def generate(path, *, narration="Today is June twelfth nineteen ninety four. We are filming in the garden.",
             overlay="JUNE 18, 1994", color="0x142331"):
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-n",
        "-f", "lavfi", "-i", f"color=c={color}:s=640x360:r=25:d=14",
        "-f", "lavfi", "-i", f"flite=text={narration}:voice=slt",
        "-vf", f"drawtext=text='{overlay}':fontcolor=white:fontsize=52:x=(w-tw)/2:y=(h-th)/2:enable='between(t,8,13)'",
        "-af", "adelay=1000,apad", "-t", "14", "-c:a", "aac", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", str(path),
    ], check=True)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
