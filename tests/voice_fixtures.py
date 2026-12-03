"""Create seven 24-second voice fixtures from OpenSLR's CC BY 4.0 LibriSpeech test-clean.

Usage: python tests/voice_fixtures.py test-clean.tar.gz NEW_DIRECTORY
Each recording uses consecutive utterances from one chapter, separated by 150 ms.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile


# reader ID, chapter ID, public LibriVox reader credit
CHAPTERS = [
    ("121", "121726", "Nikolle Doolin"), ("121", "123852", "Nikolle Doolin"),
    ("237", "126133", "rachelellen"), ("237", "134493", "rachelellen"),
    ("1284", "1180", "Daniel Anaya"), ("1284", "134647", "Daniel Anaya"),
    ("1221", "135766", "Dianne"),
]


def create(archive, dest):
    checksum = hashlib.md5()
    with archive.open("rb") as source:
        for block in iter(lambda: source.read(8 << 20), b""):
            checksum.update(block)
    if checksum.hexdigest() != "32fa31d27d2e1cad72775fee3f4849a9":
        raise ValueError("Expected the published LibriSpeech test-clean archive")
    dest.mkdir()
    recordings = dest / "fixtures"
    recordings.mkdir()
    # A single streaming pass reads only the seven selected chapters into memory.
    audio = {chapter: bytearray() for _, chapter, _ in CHAPTERS}
    members = {chapter: [] for chapter in audio}
    with tarfile.open(archive, "r|gz") as corpus:
        # Archive ordering need not match utterance order.
        parts = {}
        for entry in corpus:
            path = Path(entry.name)
            chapter = path.parent.name
            if chapter in audio and path.suffix == ".flac":
                parts[entry.name] = corpus.extractfile(entry).read()
        for name, raw in sorted(parts.items()):
            chapter = Path(name).parent.name
            buf = audio[chapter]
            if len(buf) >= 24 * 32000:
                continue
            pcm = subprocess.check_output(["ffmpeg","-v","error","-f","flac","-i","pipe:0",
                                           "-ac","1","-ar","16000","-f","s16le","pipe:1"],input=raw)
            if buf:
                buf.extend(bytes(4800))
            buf.extend(pcm)
            members[chapter].append({"name":name, "sha256":hashlib.sha256(raw).hexdigest()})
    records = []
    for i, (speaker, chapter, reader) in enumerate(CHAPTERS, 1):
        data = audio[chapter][:24 * 32000]
        if len(data) != 24 * 32000:
            raise ValueError(f"Incomplete chapter {chapter}")
        file = recordings / f"clip{i:02}.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=0x435466:s=640x360:r=25",
                        "-f","s16le","-ar","16000","-ac","1","-i","pipe:0","-t","24",
                        "-map","0:v","-map","1:a","-c:v","libx264","-pix_fmt","yuv420p",
                        "-c:a","aac","-b:a","96k","-movflags","+faststart",str(file)],input=data,check=True)
        records.append(dict(file=file.name, reader_id=speaker, chapter=chapter, reader=reader,
                            members=members[chapter], sha256=hashlib.sha256(file.read_bytes()).hexdigest()))
    (dest/"plan.json").write_text(json.dumps({
        "corpus":"LibriSpeech test-clean", "license":"CC BY 4.0", "url":"https://www.openslr.org/12/",
        "attribution":"Vassil Panayotov, Guoguo Chen, Daniel Povey and Sanjeev Khudanpur. Excerpts joined, trimmed and wrapped in video.",
        "records":records},indent=2),encoding="utf-8")


if __name__ == "__main__":
    create(*map(Path, sys.argv[1:]))
