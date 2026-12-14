import tempfile, unittest, json, hashlib
from pathlib import Path
from check058 import check

class Check(unittest.TestCase):
    def test_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            path=root/'manifests/registry.ollama.ai/library/qwen3/4b'
            path.parent.mkdir(parents=True)
            digest=hashlib.sha256(b'abc').hexdigest()
            layer=dict(size=3,digest='sha256:'+digest)
            blob=root/'blobs'/('sha256-'+digest)
            blob.parent.mkdir()
            blob.write_bytes(b'abc')
            path.write_text(json.dumps(dict(config=layer,layers=[layer])))
            pinned=hashlib.sha256(path.read_bytes()).hexdigest()
            check(root,pinned)
            with self.assertRaises(ValueError): check(root)
            blob.write_bytes(b'xyz')
            with self.assertRaises(ValueError): check(root,pinned)
            saved=blob.rename(root/'redirect')
            blob.symlink_to(saved)
            with self.assertRaises(ValueError): check(root,pinned)
