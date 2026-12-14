"""Verify offline Qwen manifest and every referenced model layer before launch."""
import hashlib
import json
from pathlib import Path
import re

EXPECTED='359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7'

def require_file(root, path):
    if path.resolve()!=path or not path.is_relative_to(root) or not path.is_file():
        raise ValueError('model file missing or redirected')

def check(root, expected=EXPECTED):
    path=root/'manifests/registry.ollama.ai/library/qwen3/4b'
    require_file(root,path)
    if path.stat().st_size>1048576:
        raise ValueError('manifest too large')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError('unexpected Qwen manifest')
    doc=json.loads(raw)
    if not doc['layers']:
        raise ValueError('empty model')
    for item in [doc['config'],*doc['layers']]:
        if not re.fullmatch(r'sha256:[a-f0-9]{64}',item['digest']):
            raise ValueError('invalid digest')
        blob=root/'blobs'/item['digest'].replace(':','-')
        require_file(root,blob)
        with blob.open('rb') as f:
            if blob.stat().st_size!=item['size'] or hashlib.file_digest(f,'sha256').hexdigest()!=item['digest'][7:]:
                raise ValueError('invalid model layer')

if __name__=='__main__':
    check(Path('/opt/sjm058/models'))
