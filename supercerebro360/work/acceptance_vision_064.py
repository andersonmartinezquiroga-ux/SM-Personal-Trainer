"""Test actual CPU inference on public non-person sample images, offline."""
import io
import os
import tempfile
import time
from pathlib import Path
from PIL import Image
from skimage import data
import torch
from vision_local import VisionLocal,decode

def encode(array):
    with io.BytesIO() as out:
        Image.fromarray(array).save(out,format="PNG")
        return out.getvalue()

def reject(expected,fn):
    try: fn()
    except expected: return
    raise AssertionError("invalid input accepted")

def main():
    assert __debug__
    torch.set_num_threads(2)
    model=VisionLocal(os.environ["VISION_WEIGHTS"])
    fixtures=[("chelsea",data.chelsea(),{"tabby","tiger cat","Egyptian cat"}),
              ("coffee",data.coffee(),{"espresso","coffee mug","cup"})]
    hits=0
    for name,array,labels in fixtures:
        blob=encode(array)
        started=time.monotonic()
        result=model.classify(blob,consent=True)
        predicted={x["label"] for x in result["predictions"]}
        hit=bool(labels & predicted)
        hits+=hit
        print("VISION_CASE",name,result,"hit",hit,"seconds",round(time.monotonic()-started,3))
        assert result["requires_review"] is True
        assert all(0<=x["score"]<=1 for x in result["predictions"])
        assert model.classify(blob,consent=True)==result
    reject(PermissionError,lambda:model.classify(blob,consent=False))
    reject(ValueError,lambda:model.classify(b"invalid",consent=True))
    with io.BytesIO() as buf:
        Image.new("RGB",(2001,2001)).save(buf,format="PNG")
        reject(ValueError,lambda:decode(buf.getvalue(),True))
    with tempfile.TemporaryDirectory() as tmp:
        invalid=Path(tmp)/"bad.pth"
        invalid.write_bytes(b"bad weights")
        reject(ValueError,lambda:VisionLocal(invalid))
    print(f"VISION064_RESULT actual_model=1 samples={len(fixtures)} top3_hits={hits} consent_denied=1 malformed_denied=1 oversized_denied=1 bad_weights_denied=1 repeatable=1")
    assert hits==len(fixtures),"lab labels not found in top three"

if __name__=="__main__": main()
