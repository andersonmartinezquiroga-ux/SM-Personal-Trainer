"""Verify output bytes, seeded replay and bounded request contract."""
import io
import json
import os
from pathlib import Path
from PIL import Image
from image_local import LocalImageGenerator,request

def reject(kind,fn):
    try: fn()
    except kind: return
    raise AssertionError("request accepted")

def main():
    assert __debug__
    reject(PermissionError,lambda:request("landscape",42,False))
    reject(ValueError,lambda:request("unrestricted prompt",42,True))
    reject(ValueError,lambda:request("landscape",-1,True))
    generator=LocalImageGenerator(os.environ["SC360_IMAGE_MODEL"])
    first,metadata=generator.generate("landscape",seed=42,consent=True)
    repeated,second=generator.generate("landscape",seed=42,consent=True)
    assert first==repeated and metadata==second
    with Image.open(io.BytesIO(first)) as pic:
        assert pic.format=="PNG" and pic.size==(256,256)
        pic.verify()
    out=Path(os.environ["SC360_IMAGE_OUTPUT"])
    out.mkdir(mode=0o700,exist_ok=False)
    (out/"landscape.png").write_bytes(first)
    (out/"metadata.json").write_text(json.dumps(metadata,indent=2))
    print("IMAGE065_RESULT",json.dumps(metadata),"replay_exact=1 consent_denied=1 arbitrary_prompt_denied=1 invalid_seed_denied=1")

if __name__=="__main__": main()
