"""Explicit-consent local Spanish WAV transcription; no upload or audio retention."""
import hashlib
import io
import os
import subprocess
import tempfile
import wave
from pathlib import Path

MODEL_SHA256="be07e048e1e599ad46341c8d2a135645097a538221678b7acdd1b1919c6e1b21"
MODEL="whisper-tiny-multilingual"
MAX_SECONDS=30
MAX_BYTES=2_000_000

def transcribe(audio, *, consent, executable, model):
    if consent is not True:
        raise PermissionError("explicit consent required")
    if type(audio) is not bytes or not 44<=len(audio)<=MAX_BYTES:
        raise ValueError("invalid audio size")
    try:
        with wave.open(io.BytesIO(audio),"rb") as wav:
            if (wav.getnchannels(),wav.getsampwidth(),wav.getframerate(),wav.getcomptype())!=(1,2,16000,"NONE"):
                raise ValueError("16 kHz mono PCM16 WAV required")
            frames=wav.getnframes()
            if not 1<=frames<=16000*MAX_SECONDS or len(wav.readframes(frames))!=frames*2:
                raise ValueError("invalid duration or truncated audio")
    except (wave.Error,EOFError) as exc:
        raise ValueError("invalid WAV") from exc
    exe=Path(executable).resolve(strict=True)
    weights=Path(model).resolve(strict=True)
    if not exe.is_file() or not os.access(exe,os.X_OK) or not weights.is_file():
        raise RuntimeError("local runtime unavailable")
    with weights.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=MODEL_SHA256:
            raise RuntimeError("model integrity mismatch")
    with tempfile.TemporaryDirectory(prefix="sc360-whisper-") as tmp:
        root=Path(tmp)
        input_file=root/"voice.wav"
        input_file.write_bytes(audio)
        output=root/"transcript"
        command=[str(exe),"-m",str(weights),"-f",str(input_file),"-l","es","-t","2","-ng","-nt","-otxt","-of",str(output)]
        try:
            subprocess.run(command,cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL,check=True,timeout=90,
                           env={"PATH":os.defpath,"HOME":tmp,"LANG":"C.UTF-8"})
        except (OSError,subprocess.SubprocessError) as exc:
            raise RuntimeError("local transcription unavailable") from exc
        result=output.with_suffix(".txt")
        if not result.is_file() or result.stat().st_size>8192:
            raise RuntimeError("invalid transcript")
        text=result.read_text(encoding="utf-8").strip()
        if not text:
            raise RuntimeError("no speech recognized")
        return {"model":MODEL,"model_sha256":MODEL_SHA256,"language":"es","transcript":text,"requires_review":True}
