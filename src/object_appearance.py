"""Compare the color distribution and layout inside a detector's source-pixel box."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

import cv2
import numpy as np


def describe(image, bbox):
    height, width = image.shape[:2]
    x, y, right, bottom = bbox
    crop = image[max(0, int(y)):min(height, int(np.ceil(bottom))),
                 max(0, int(x)):min(width, int(np.ceil(right)))]
    if not crop.size:
        return None
    lab = cv2.cvtColor(cv2.resize(crop, (32, 32), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2LAB)
    hist = cv2.calcHist([lab], [0, 1, 2], None, [8, 4, 4], [0, 256] * 3)
    layout = cv2.resize(lab, (4, 4), interpolation=cv2.INTER_AREA)
    return {"hist": hist.astype(int).ravel().tolist(), "layout": layout.ravel().tolist()}


def from_saved_frames(request):
    result = {}
    for database, frames in request.items():
        uri = Path(database).as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            for frame, objects in frames.items():
                png, checksum = db.execute("SELECT png,png_sha FROM frames WHERE id=?", (frame,)).fetchone()
                if hashlib.sha256(png).hexdigest() != checksum:
                    raise ValueError("saved object frame failed its checksum")
                image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
                for key, bbox in objects:
                    result[key] = describe(image, bbox)
    return result


if __name__ == "__main__":
    json.dump(from_saved_frames(json.load(sys.stdin)), sys.stdout)
