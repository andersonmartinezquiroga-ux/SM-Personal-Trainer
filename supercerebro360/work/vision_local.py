"""Consent-gated local object classification; no identity or medical inference."""
import hashlib
import io
import warnings
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError
import torch
from torchvision.models import resnet18, ResNet18_Weights

MODEL="torchvision-resnet18-imagenet1k-v1"
MODEL_SHA256="f37072fd47e89c5e827621c5baffa7500819f7896bbacec160b1a16c560e07ec"
MAX_BYTES=8*1024*1024
MAX_PIXELS=4_000_000

def decode(data,consent):
    if consent is not True:
        raise PermissionError("explicit consent required")
    if type(data) is not bytes or not 1<=len(data)<=MAX_BYTES:
        raise ValueError("invalid image size")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data),formats=["PNG","JPEG"]) as src:
                if src.width*src.height>MAX_PIXELS or getattr(src,"n_frames",1)!=1:
                    raise ValueError("image limits")
                src.verify()
            with Image.open(io.BytesIO(data),formats=["PNG","JPEG"]) as src:
                clean=ImageOps.exif_transpose(src).convert("RGB")
                clean.info.clear()
                return clean
    except (OSError,UnidentifiedImageError,Image.DecompressionBombError,Image.DecompressionBombWarning) as exc:
        raise ValueError("invalid image") from exc

class VisionLocal:
    def __init__(self,weights_path):
        with Path(weights_path).open("rb") as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest()!=MODEL_SHA256:
                raise ValueError("model integrity mismatch")
        self.model=resnet18(weights=None)
        self.model.load_state_dict(torch.load(weights_path,map_location="cpu",weights_only=True),strict=True)
        self.model.eval()
        self.preprocess=ResNet18_Weights.IMAGENET1K_V1.transforms()
        self.labels=ResNet18_Weights.IMAGENET1K_V1.meta["categories"]
    def classify(self,data,*,consent):
        image=decode(data,consent)
        with torch.inference_mode():
            probabilities=self.model(self.preprocess(image).unsqueeze(0)).softmax(dim=1)[0]
            values,indices=probabilities.topk(3)
        results=[{"label":self.labels[int(i)],"score":float(v)} for v,i in zip(values,indices)]
        return {"model":MODEL,"model_sha256":MODEL_SHA256,"predictions":results,
                "requires_review":True,"uncertain":results[0]["score"]<0.5}
