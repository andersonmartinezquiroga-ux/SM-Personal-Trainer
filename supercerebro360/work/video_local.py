"""Bounded offline lab: import a consented PNG and PCM WAV, export MP4."""
import hashlib
import io
import json
import os
import subprocess
import tempfile
import wave
from pathlib import Path
from PIL import Image

def export_clip(png,wav,*,consent,ffmpeg="/usr/bin/ffmpeg",ffprobe="/usr/bin/ffprobe"):
    if consent is not True: raise PermissionError("explicit consent required")
    if type(png) is not bytes or not 1<=len(png)<=4_000_000 or type(wav) is not bytes or not 44<=len(wav)<=2_000_000:
        raise ValueError("input size")
    with Image.open(io.BytesIO(png),formats=["PNG"]) as im:
        if im.width*im.height>1_000_000 or getattr(im,"n_frames",1)!=1:
            raise ValueError("image limits")
        clean=im.convert("RGB").resize((480,270))
        clean.info.clear()
    with wave.open(io.BytesIO(wav),"rb") as src:
        n=src.getnframes()
        if (src.getnchannels(),src.getsampwidth(),src.getframerate(),src.getcomptype())!=(1,2,16000,"NONE") or not 16000<=n<=160000:
            raise ValueError("audio format or duration")
        pcm=src.readframes(n)
        if len(pcm)!=n*2: raise ValueError("truncated audio")
    duration=n/16000
    with tempfile.TemporaryDirectory(prefix="sc360-media-") as tmp:
        root=Path(tmp)
        clean.save(root/"frame.png")
        with wave.open(str(root/"audio.wav"),"wb") as out:
            out.setparams((1,2,16000,0,"NONE","not compressed"))
            out.writeframes(pcm)
        target=root/"clip.mp4"
        def run(exe,args):
            return subprocess.run([str(Path(exe).resolve(strict=True)),*args],cwd=root,
                stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                timeout=45,check=True,env={"PATH":os.defpath,"HOME":tmp,"LANG":"C.UTF-8"}).stdout
        run(ffmpeg,["-nostdin","-v","error","-protocol_whitelist","file,pipe","-loop","1","-framerate","24","-i","frame.png","-protocol_whitelist","file,pipe","-i","audio.wav","-t",str(duration),"-map","0:v:0","-map","1:a:0","-c:v","libx264","-threads","2","-pix_fmt","yuv420p","-c:a","aac","-b:a","64k","-map_metadata","-1","-movflags","+faststart",str(target)])
        probe=json.loads(run(ffprobe,["-v","error","-show_streams","-show_format","-of","json",str(target)]))
        streams={s["codec_type"]:s for s in probe["streams"]}
        if set(streams)!={"video","audio"} or len(probe["streams"])!=2: raise RuntimeError("invalid streams")
        v,a=streams["video"],streams["audio"]
        if (v["codec_name"],a["codec_name"],v["width"],v["height"])!=("h264","aac",480,270):
            raise RuntimeError("invalid format")
        vd,ad=float(v["duration"]),float(a["duration"])
        if abs(vd-ad)>0.1 or abs(vd-duration)>0.1 or abs(float(v["start_time"])-float(a["start_time"]))>0.1:
            raise RuntimeError("stream timing mismatch")
        if target.stat().st_size>5_000_000: raise RuntimeError("output limit")
        data=target.read_bytes()
        run(ffmpeg,["-nostdin","-v","error","-i",str(target),"-f","null","-"])
        return data,{"mime":"video/mp4","sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data),"video_codec":"h264","audio_codec":"aac","width":480,"height":270,"video_seconds":vd,"audio_seconds":ad,"requires_review":True}
