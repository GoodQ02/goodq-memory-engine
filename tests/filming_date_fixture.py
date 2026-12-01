"""Generate an original CC0 test recording with conflicting June 1994 dates.

Requires FFmpeg with Flite, drawtext and libx264. No external media inputs.
"""
from pathlib import Path
import subprocess
import sys


def generate(path):
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-n",
        "-f", "lavfi", "-i", "color=c=0x142331:s=640x360:r=25:d=14",
        "-f", "lavfi", "-i", "flite=text=Today is June twelfth nineteen ninety four. We are filming in the garden.:voice=slt",
        "-vf", "drawtext=text='JUNE 18, 1994':fontcolor=white:fontsize=52:x=(w-tw)/2:y=(h-th)/2:enable='between(t,8,13)'",
        "-af", "adelay=1000,apad", "-t", "14", "-c:a", "aac", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", str(path),
    ], check=True)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
