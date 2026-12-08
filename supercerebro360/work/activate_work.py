"""Owner-operated Windows activation: local Qwen, acceptance, optional login startup."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from acceptance import acceptance
from probe_local import request

MODELS = {'qwen3:0.6b': '523 MB', 'qwen3:1.7b': '1.4 GB', 'qwen3:4b': '2.5 GB'}
HERE = Path(__file__).resolve().parent
STARTUP_NAME = 'SJM_WORK01_inicio.cmd'
MARKER = 'rem SJM WORK 01 owner startup v1'


def catalog():
    return {m['name'] for m in request('/api/tags')['models']}


def locate_ollama():
    path = shutil.which('ollama')
    if path:
        return path
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        candidate = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'Ollama' / 'ollama.exe'
        if candidate.is_file():
            return str(candidate)
    return None


def startup_text(python, launcher, root, model):
    if model not in MODELS:
        raise ValueError('modelo no permitido')
    values = [str(python), str(launcher), str(root)]
    if any(not v or any(c in v for c in '\r\n%"!') for v in values):
        raise ValueError('ruta incompatible con CMD; use una carpeta sencilla')
    return '\r\n'.join(['@echo off', MARKER, 'setlocal DisableDelayedExpansion',
        'cd /d "'+str(Path(launcher).parent)+'"',
        '"'+values[0]+'" "'+values[1]+'" --root "'+values[2]+'" --model '+model,
        'if errorlevel 1 pause', ''])


def register_startup(folder, content, encoding='utf-8'):
    target = Path(folder) / STARTUP_NAME
    data = content.encode(encoding)
    if target.exists():
        if target.read_bytes() == data:
            return 'already_registered'
        raise FileExistsError('inicio previo diferente; no se sobrescribe')
    with target.open('xb') as f:
        f.write(data)
    return 'registered'


def unregister_startup(folder, encoding='utf-8'):
    target = Path(folder) / STARTUP_NAME
    if not target.exists():
        return 'not_registered'
    if MARKER not in target.read_text(encoding=encoding).splitlines():
        raise ValueError('archivo de inicio no reconocido; no se elimina')
    target.unlink()
    return 'removed'


def startup_folder():
    if os.name != 'nt' or not os.environ.get('APPDATA'):
        raise RuntimeError('inicio automático disponible solo en Windows')
    folder = Path(os.environ['APPDATA']) / 'Microsoft/Windows/Start Menu/Programs/Startup'
    if not folder.is_dir():
        raise RuntimeError('carpeta Inicio no localizada; use shell:startup')
    return folder


def prepare(model, lab, allow_download=False, *, list_models=catalog, find=locate_ollama,
            run=subprocess.run, verify=acceptance):
    if model not in MODELS:
        raise ValueError('modelo no permitido')
    try:
        models = list_models()
    except Exception:
        return {'passed':False,'reason':'runtime_unavailable', 'model':model}
    if model not in models:
        if not allow_download:
            return {'passed':False,'reason':'model_missing', 'model':model}
        exe = find()
        if not exe:
            return {'passed':False,'reason':'ollama_cli_missing', 'model':model}
        try:
            result = run([exe,'pull',model], timeout=1800, check=False,
                env={**os.environ,'OLLAMA_HOST':'127.0.0.1:11434'})
            if result.returncode or model not in list_models():
                return {'passed':False,'reason':'download_failed','model':model}
        except (OSError, subprocess.SubprocessError):
            return {'passed':False,'reason':'download_failed','model':model}
        except Exception:
            return {'passed':False,'reason':'runtime_unavailable','model':model}
    Path(lab).mkdir(parents=True, exist_ok=True)
    return verify(model, lab)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', choices=MODELS, default='qwen3:0.6b')
    p.add_argument('--root', type=Path, default=HERE/'datos_work')
    p.add_argument('--interactive', action='store_true')
    p.add_argument('--remove-startup', action='store_true')
    a = p.parse_args()
    if a.remove_startup:
        print(unregister_startup(startup_folder(),'mbcs')); return 0
    if not a.interactive:
        p.error('use --interactive to authorize the synthetic test')
    print('SJM WORK: modelo local. Sin API de pago. Use solo un Ollama local confiable.')
    print('Modelo:', a.model, '| descarga aproximada:', MODELS[a.model])
    if input('¿Autoriza la prueba y descargar este modelo si falta? Escriba SI: ').strip().upper() != 'SI':
        print('Cancelado sin cambios.'); return 1
    result = prepare(a.model,HERE/'pruebas_aceptacion',True)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if not result.get('passed'):
        print('No se activó el arranque. Si Ollama falta, instálelo desde https://ollama.com/download/windows y ábralo.')
        print('Si el plan no coincide, pruebe un modelo mayor con --model qwen3:1.7b, sujeto a recursos.')
        return 2
    if os.name == 'nt' and input('¿Iniciar WORK con recuperación limitada al ingresar en Windows? Escriba SI: ').strip().upper() == 'SI':
        try:
            print(register_startup(startup_folder(),startup_text(sys.executable,HERE/'guardian.py',a.root.resolve(),a.model),'mbcs'))
        except (OSError,ValueError,RuntimeError) as e:
            print('Inicio automático no instalado:',e)
    if input('¿Abrir WORK ahora? Escriba SI: ').strip().upper() == 'SI':
        return subprocess.call([sys.executable,str(HERE/'guardian.py'),'--root',str(a.root.resolve()),'--model',a.model])
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
