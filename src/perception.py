"""Sample-level objects and anonymous face appearances on source pixels."""
import io
import sqlite3
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from inference import LOCK, model
from object_appearance import describe
import cv2
import numpy as np

CLASSES = ("person|bicycle|car|motorcycle|airplane|bus|train|truck|boat|traffic light|fire hydrant|"
           "stop sign|parking meter|bench|bird|cat|dog|horse|sheep|cow|elephant|bear|zebra|giraffe|"
           "backpack|umbrella|handbag|tie|suitcase|frisbee|skis|snowboard|sports ball|kite|baseball bat|"
           "baseball glove|skateboard|surfboard|tennis racket|bottle|wine glass|cup|fork|knife|spoon|bowl|"
           "banana|apple|sandwich|orange|broccoli|carrot|hot dog|pizza|donut|cake|chair|couch|potted plant|"
           "bed|dining table|toilet|tv|laptop|mouse|remote|keyboard|cell phone|microwave|oven|toaster|sink|"
           "refrigerator|book|clock|vase|scissors|teddy bear|hair drier|toothbrush").split("|")


def asset(name, variable):
    folder = model(name, variable)
    file, = LOCK[name]["files"]
    return str(folder / file)


def boxes(net, image, grid, strides):
    height,width = image.shape[:2]
    scale = min(640/width,640/height)
    resized = cv2.resize(image,(max(1,int(width*scale)),max(1,int(height*scale))))
    canvas = np.full((640,640,3),114,np.float32)
    canvas[:resized.shape[0],:resized.shape[1]] = resized
    net.setInput(canvas.transpose(2,0,1)[None])
    data = net.forward()[0]
    centers = (data[:,:2]+grid)*strides/scale
    sizes = np.exp(data[:,2:4])*strides/scale
    xywh = np.concatenate([centers-sizes/2,sizes],axis=1)
    scores = data[:,4:5]*data[:,5:]
    probs, classes = scores.max(1),scores.argmax(1)
    for idx in cv2.dnn.NMSBoxesBatched(xywh.tolist(),probs.tolist(),classes.tolist(),0.5,0.5):
        x,y,w,h = xywh[idx]
        yield {"kind":"object","text":CLASSES[classes[idx]], "score":float(probs[idx]),
               "bbox":[max(0,float(x)),max(0,float(y)),min(width,float(x+w)),min(height,float(y+h))]}


def run(path):
    cv2.setNumThreads(4)
    net = cv2.dnn.readNetFromONNX(asset("opencv_yolox","GOODQ_OBJECT_MODEL"))
    faces = cv2.FaceDetectorYN.create(asset("opencv_yunet","GOODQ_FACE_MODEL"),"", (320,320))
    encoder = cv2.FaceRecognizerSF.create(asset("opencv_sface","GOODQ_FACE_EMBED"),"")
    grid, strides = [], []
    for s in (8,16,32):
        xy = np.stack(np.meshgrid(np.arange(640//s),np.arange(640//s)),axis=-1).reshape(-1,2)
        grid.extend(xy)
        strides.extend([s]*len(xy))
    grid,strides = np.asarray(grid),np.asarray(strides)[:,None]
    result = []
    with sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True) as db:
        for key,png in db.execute("SELECT id,png FROM frames ORDER BY id"):
            im = cv2.imdecode(np.frombuffer(png,np.uint8),cv2.IMREAD_COLOR)
            items = list(boxes(net,im,grid,strides))
            for item in items:
                item["appearance_v1"] = describe(im, item["bbox"])
            faces.setInputSize((im.shape[1],im.shape[0]))
            _, detected = faces.detect(im)
            for face in [] if detected is None else detected:
                embedding = encoder.feature(encoder.alignCrop(im,face)).reshape(-1)
                vec = embedding / np.linalg.norm(embedding)
                x,y,w,h = map(float,face[:4])
                items.append({"kind":"face","text":"","bbox":[x,y,x+w,y+h],
                              "score":float(face[-1]),"vector":vec.tolist()})
            result.extend({**item,"frame_id":key} for item in items)
    return {"observations":result,"runtime":cv2.__version__,"device":"cpu",
            "models":{key:LOCK[key]["revision"] for key in ("opencv_yolox","opencv_yunet","opencv_sface")}}


if __name__=="__main__":
    import json
    Path(sys.argv[2]).write_text(json.dumps(run(sys.argv[1]),allow_nan=False),encoding="utf-8")
