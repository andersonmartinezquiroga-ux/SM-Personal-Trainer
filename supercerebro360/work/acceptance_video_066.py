"""Real local multimedia export using synthetic inputs; no personal media."""
import hashlib
import io
import json
import math
import os
import struct
import wave
from pathlib import Path
from PIL import Image,ImageDraw
from video_local import export_clip

def reject(kind,fn):
    try: fn()
    except kind: return
    raise AssertionError("invalid request accepted")

def main():
    assert __debug__
    im=Image.new("RGB",(480,270),"#233953")
    d=ImageDraw.Draw(im)
    d.rectangle((20,20,460,250),outline="#b4c5d5",width=3)
    d.text((40,120),"SJM 360 - multimedia lab",fill="white")
    with io.BytesIO() as b:
        im.save(b,format="PNG")
        png=b.getvalue()
    with io.BytesIO() as b:
        with wave.open(b,"wb") as w:
            w.setparams((1,2,16000,0,"NONE","not compressed"))
            w.writeframes(b"".join(struct.pack("<h",int(4000*math.sin(2*math.pi*440*i/16000))) for i in range(32000)))
        wav=b.getvalue()
    reject(PermissionError,lambda:export_clip(png,wav,consent=False))
    reject(ValueError,lambda:export_clip(png,b"",consent=True))
    data,metadata=export_clip(png,wav,consent=True)
    assert metadata["sha256"]==hashlib.sha256(data).hexdigest()
    assert abs(metadata["audio_seconds"]-2.0)<=0.1 and abs(metadata["video_seconds"]-2.0)<=0.1
    assert data[4:8]==b"ftyp" and metadata["bytes"]==len(data)
    out=Path(os.environ["SC360_MEDIA_OUTPUT"])
    out.mkdir(mode=0o700,exist_ok=False)
    (out/"clip.mp4").write_bytes(data)
    (out/"metadata.json").write_text(json.dumps(metadata,indent=2))
    print("VIDEO066_RESULT",json.dumps(metadata),"decode_verified=1 consent_denied=1 invalid_audio_denied=1")
if __name__=="__main__": main()
