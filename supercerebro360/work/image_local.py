"""Bounded CPU diffusion lab. Only fixed non-person prompts; no public API."""
import hashlib
import io
import os
from pathlib import Path

MODEL="segmind/tiny-sd"
REVISION="eb96475fb310d86c982b40a56952cbb7d3e77800"
LICENSE="CreativeML OpenRAIL-M"
TEMPLATES={
    "landscape":"A peaceful mountain landscape with a lake, blue sky, digital painting, no people",
    "still_life":"A blue ceramic vase and a green apple on a wooden table, still life painting, no people",
}
def request(template,seed,consent):
    if consent is not True: raise PermissionError("explicit consent required")
    if type(template) is not str or template not in TEMPLATES: raise ValueError("fixed lab template required")
    if type(seed) is not int or not 0<=seed<2**32: raise ValueError("invalid seed")
    return TEMPLATES[template]

class LocalImageGenerator:
    def __init__(self,model_dir):
        if os.environ.get("HF_HUB_OFFLINE")!="1" or os.environ.get("TORCH_FORCE_WEIGHTS_ONLY_LOAD")!="1":
            raise RuntimeError("offline and safe loading required")
        from diffusers import StableDiffusionPipeline
        import torch
        self.torch=torch
        torch.set_num_threads(2)
        torch.use_deterministic_algorithms(True)
        self.pipe=StableDiffusionPipeline.from_pretrained(str(Path(model_dir).resolve(strict=True)),
            local_files_only=True,torch_dtype=torch.float32,use_safetensors=False)
        self.pipe.to("cpu")
        self.pipe.enable_attention_slicing()
        self.pipe.set_progress_bar_config(disable=True)
    def generate(self,template,*,seed,consent):
        prompt=request(template,seed,consent)
        result=self.pipe(prompt,height=256,width=256,num_inference_steps=12,
                         generator=self.torch.Generator(device="cpu").manual_seed(seed))
        if len(result.images)!=1 or (result.nsfw_content_detected and any(result.nsfw_content_detected)):
            raise RuntimeError("output rejected")
        image=result.images[0].convert("RGB")
        if image.size!=(256,256) or max(b-a for a,b in image.getextrema())<20:
            raise RuntimeError("invalid or blank image")
        with io.BytesIO() as buf:
            image.save(buf,format="PNG")
            png=buf.getvalue()
        if not 1000<=len(png)<=1024*1024: raise RuntimeError("invalid output size")
        return png,{"model":MODEL,"revision":REVISION,"license":LICENSE,"template":template,
                    "seed":seed,"width":256,"height":256,"mime":"image/png",
                    "sha256":hashlib.sha256(png).hexdigest(),"bytes":len(png),
                    "requires_visual_review":True,"public_serving":False}
