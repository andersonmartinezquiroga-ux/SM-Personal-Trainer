"""Real multilingual Whisper inference with synthetic Spanish audio and measured WER."""
import os
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from whisper_local import transcribe

def words(text):
    return re.findall(r"[a-z0-9]+",unicodedata.normalize("NFKD",text.lower()).encode("ascii","ignore").decode())

def edit(a,b):
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        nxt=[i]
        for j,y in enumerate(b,1):
            nxt.append(min(row[j]+1,nxt[-1]+1,row[j-1]+(x!=y)))
        row=nxt
    return row[-1]

def main():
    assert __debug__
    exe,model=os.environ["WHISPER_CLI"],os.environ["WHISPER_MODEL"]
    cases=["Buenos días, hoy vamos a caminar.",
           "La actividad física mejora la salud.",
           "Respira despacio y mueve los brazos."]
    total=errors=0
    with tempfile.TemporaryDirectory(prefix="sc360-synthetic-voice-") as tmp:
        root=Path(tmp)
        for i,reference in enumerate(cases):
            src=root/(str(i)+"-source.wav")
            dst=root/(str(i)+".wav")
            subprocess.run(["espeak-ng","-v","es","-s","135","-w",str(src),reference],check=True,timeout=15)
            subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-y","-i",str(src),"-ar","16000","-ac","1","-c:a","pcm_s16le",str(dst)],check=True,timeout=15)
            audio=dst.read_bytes()
            result=transcribe(audio,consent=True,executable=exe,model=model)
            assert result["requires_review"] is True
            a,b=words(reference),words(result["transcript"])
            n=edit(a,b)
            total+=len(a);errors+=n
            print("VOICE_CASE",i+1,"reference=",reference,"hypothesis=",result["transcript"],"errors=",n)
        try: transcribe(audio,consent=False,executable=exe,model=model)
        except PermissionError: pass
        else: raise AssertionError("consent bypass")
        try: transcribe(b"not audio"*10,consent=True,executable=exe,model=model)
        except ValueError: pass
        else: raise AssertionError("invalid audio accepted")
        try: transcribe(audio,consent=True,executable=exe,model=str(src))
        except RuntimeError: pass
        else: raise AssertionError("incorrect weights accepted")
    wer=errors/total
    print(f"WHISPER063_RESULT real_model=1 synthetic_clips={len(cases)} words={total} errors={errors} WER={wer:.4f} consent_denied=1 invalid_audio_denied=1 bad_model_denied=1")
    assert wer<=0.50, "synthetic speech quality below lab threshold"

if __name__=="__main__": main()
