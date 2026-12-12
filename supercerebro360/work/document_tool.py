"""Plain-text owner deliverable for the local WORK allowlist; no code or network."""
import hashlib
import os
import secrets
import unicodedata
from pathlib import Path

NAME = 'documento.txt'


def _clean(value, limit, multiline):
    if not isinstance(value, str):
        raise ValueError('document fields must be text')
    value = value.replace('\r\n', '\n').replace('\r', '\n')
    if any(unicodedata.category(c) in {'Cc', 'Cf', 'Cs'} and
           not (multiline and c in '\n\t') for c in value):
        raise ValueError('document contains unsupported control characters')
    value = value.strip()
    if not value or len(value.encode('utf-8')) > limit:
        raise ValueError('document field exceeds the UTF-8 limit or is empty')
    return value


def validate_document(title, body):
    return _clean(title, 240, False), _clean(body, 8192, True)


def render_document(title, body):
    title, body = validate_document(title, body)
    return (title + '\n\n' + body + '\n').encode('utf-8')


def build_document(folder, title, body):
    data = render_document(title, body)
    folder = Path(folder)
    if not folder.is_absolute() or folder.resolve() != folder:
        raise ValueError('unexpected output folder')
    folder.mkdir(parents=True, exist_ok=True)
    if folder.resolve(strict=True) != folder:
        raise ValueError('unexpected output folder')
    target = folder / NAME
    tmp = folder / ('.documento-' + secrets.token_hex(12))
    try:
        with tmp.open('xb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if target.is_symlink():
            raise ValueError('unexpected output file')
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    if target.read_bytes() != data:
        raise RuntimeError('document verification failed')
    return {'path': str(target), 'sha256': hashlib.sha256(data).hexdigest(),
            'bytes': len(data), 'checks': ['utf8', 'fixed_name', 'readback'],
            'plan': ['validate', 'write', 'verify', 'deliver'],
            'worker': 'work01', 'engine': 'deterministic_local_text'}
