"""Join the public June appearance to an original July mention-only segment."""
from pathlib import Path
import subprocess
import sys

from filming_date_fixture import generate


def make(appearance, directory):
    july = directory / "July mention.mp4"
    generate(july, narration="Today is July twelfth nineteen ninety four. The book mentions Barack Obama.",
             overlay="JULY 18, 1994", color="0x302318")
    movie = directory / "Two months.mp4"
    subprocess.run(["ffmpeg","-v","error","-n","-i",appearance,"-i",july,"-filter_complex",
                    "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]","-map","[v]","-map","[a]",
                    "-c:v","libx264","-c:a","aac",movie],check=True)
    return movie


if __name__ == "__main__":
    make(Path(sys.argv[1]),Path(sys.argv[2]))
