"""Generate an original CC0 instrumental and the same music under known synthetic speech."""
import math
import struct
import subprocess
import sys
import wave
from pathlib import Path


def generate(root):
    root.mkdir(parents=True, exist_ok=True)
    bed = root / "instrumental.wav"
    rate = 16000
    chords = ((60,64,67),(57,60,64),(53,57,60),(55,59,62))
    with wave.open(str(bed),"wb") as out:
        out.setparams((1,2,rate,0,"NONE","not compressed"))
        for beat in range(32):
            chord = chords[(beat//4)%4]
            notes = [440 * 2**((note-69)/12) for note in chord]
            block = bytearray()
            for i in range(rate//2):
                t = i/rate
                tone = sum(math.sin(math.tau*f*t) for f in notes)
                lead = math.sin(math.tau*2*notes[beat%3]*t)
                envelope = min(1,t*125,(0.5-t)*60)*math.exp(-3*t)
                block.extend(struct.pack("<h",round(1600*envelope*(tone+lead))))
            out.writeframes(block)
    subprocess.run(["ffmpeg","-v","error","-n","-i",bed,"-f","lavfi","-i",
                    "flite=text=The silver bicycle is beside the garden gate:voice=slt",
                    "-filter_complex","[1:a]adelay=3000,apad[voice];[0:a][voice]amix=duration=first:normalize=0",
                    "-ar","16000","-ac","1",root/"speech-over-music.wav"],check=True)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
