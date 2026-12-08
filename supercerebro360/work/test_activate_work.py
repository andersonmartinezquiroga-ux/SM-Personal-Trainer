import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from activate_work import prepare,startup_text,register_startup,unregister_startup,STARTUP_NAME

class Tests(unittest.TestCase):
    def test_runtime_missing(self):
        def missing(): raise OSError()
        self.assertEqual(prepare('qwen3:0.6b','unused',list_models=missing)['reason'],'runtime_unavailable')
    def test_no_download_without_permission(self):
        self.assertEqual(prepare('qwen3:0.6b','unused',list_models=lambda:set(),run=lambda *a,**k:self.fail('download'))['reason'],'model_missing')
    def test_download_then_acceptance(self):
        calls=[]; catalogs=iter([set(),{'qwen3:0.6b'}])
        with tempfile.TemporaryDirectory() as root:
            result=prepare('qwen3:0.6b',root,True,list_models=lambda:next(catalogs),find=lambda:'ollama',run=lambda args,**kw:(calls.append(args) or SimpleNamespace(returncode=0)),verify=lambda m,r:{'passed':True,'model':m})
        self.assertEqual(calls,[['ollama','pull','qwen3:0.6b']]);self.assertTrue(result['passed'])
    def test_invalid_model(self):
        with self.assertRaises(ValueError):prepare('qwen3:cloud','unused')
    def test_startup_safe_no_overwrite(self):
        with tempfile.TemporaryDirectory() as root:
            data=startup_text('/python','/SJM/start_work.py','/SJM/data','qwen3:0.6b')
            self.assertEqual(register_startup(root,data),'registered');self.assertEqual(register_startup(root,data),'already_registered')
            with self.assertRaises(FileExistsError):register_startup(root,data+'extra')
            self.assertEqual(unregister_startup(root),'removed');self.assertEqual(unregister_startup(root),'not_registered')
    def test_startup_refuses_unrecognized(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/STARTUP_NAME).write_text('other')
            with self.assertRaises(ValueError):unregister_startup(root)
    def test_unsafe_path_rejected(self):
        with self.assertRaises(ValueError):startup_text('/python','/SJM/%PATH%/start_work.py','/data','qwen3:0.6b')
    def test_failed_download(self):
        self.assertEqual(prepare('qwen3:0.6b','unused',True,list_models=lambda:set(),find=lambda:'ollama',run=lambda *a,**k:SimpleNamespace(returncode=1))['reason'],'download_failed')

if __name__=='__main__':unittest.main()
