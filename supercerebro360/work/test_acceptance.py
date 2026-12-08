import json
import re
import tempfile
import unittest
from unittest.mock import patch
from acceptance import acceptance

class Tests(unittest.TestCase):
    def test_unavailable(self):
        with tempfile.TemporaryDirectory() as root, patch('acceptance.local_proposer',return_value=lambda _: (_ for _ in ()).throw(OSError())):
            r=acceptance('qwen3:0.6b',root)
            self.assertFalse(r['passed']); self.assertEqual(r['reason'],'runtime_unavailable')
    def test_wrong_plan(self):
        with tempfile.TemporaryDirectory() as root, patch('acceptance.local_proposer',return_value=lambda _:json.dumps({'steps':[{'tool':'calculator','operation':'sum'}]})):
            r=acceptance('qwen3:0.6b',root)
            self.assertFalse(r['passed']); self.assertEqual(r['reason'],'plan_mismatch'); self.assertEqual(r['artifacts'],[])
    def test_exact_plan_fixture(self):
        def propose(text):
            title=re.search(r'SJM-[0-9a-f]{8}',text).group()
            return json.dumps({'steps':[{'tool':'static_page','title':title,'description':'Prueba local'},{'tool':'calculator','operation':'multiply'}]})
        with tempfile.TemporaryDirectory() as root, patch('acceptance.local_proposer',return_value=propose):
            r=acceptance('qwen3:0.6b',root)
            self.assertTrue(r['passed']); self.assertEqual(len(r['artifacts']),2)

if __name__=='__main__':unittest.main()
