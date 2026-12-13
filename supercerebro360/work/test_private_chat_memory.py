"""Real SQLite and subprocess restart with synthetic content; model transport injected."""
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from local_chat import ChatUnavailable, make_chat
from private_chat_memory import MAX_TURNS_PER_THREAD, PrivateChatMemory


HERE = Path(__file__).resolve().parent
KEY = bytes(range(32))
CHAT = '0123456789abcdef'*2
CHAT_2 = 'f'*32


class PrivateMemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='sc360-synthetic-memory-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.memory = PrivateChatMemory(self.root,KEY)
        self.calls = []

    def send(self, path, payload=None):
        self.calls.append((path,payload))
        if path == '/api/tags':
            return {'models':[{'name':'qwen3:4b'}]}
        return {'model':'qwen3:4b','done':True,'done_reason':'stop','message':{'content':'{"answer":"Respuesta sintética"}'}}

    def test_default_is_stateless_even_when_memory_is_configured(self):
        chat = make_chat('qwen3:4b',send=self.send,memory=self.memory)
        chat('Pregunta sintética',conversation=CHAT)
        self.assertFalse(self.memory.directory.exists())
        self.assertEqual(self.memory.read(CHAT),[])
        self.assertFalse(self.memory.directory.exists())
        self.assertEqual([m['role'] for m in self.calls[-1][1]['messages']],['system','user'])
        with self.assertRaises(PermissionError):
            self.memory.remember(CHAT,'Prueba','No almacenar')
        self.assertFalse(self.memory.directory.exists())

    def test_reopening_in_a_new_process_recovers_only_exact_scope(self):
        with self.assertRaises(ValueError):
            make_chat('qwen3:4b',send=self.send)('Consulta',conversation=CHAT,retain=True)
        chat = make_chat('qwen3:4b',send=self.send,memory=self.memory)
        chat('Dato sintético LAB-74',conversation=CHAT,retain=True)
        self.assertEqual(stat.S_IMODE(self.memory.directory.stat().st_mode),0o700)
        self.assertEqual(stat.S_IMODE(self.memory.path.stat().st_mode),0o600)
        self.assertNotIn(KEY,self.memory.path.read_bytes())
        reader = """
import json, sys
from private_chat_memory import PrivateChatMemory
root, chat, different = sys.argv[1:]
same = PrivateChatMemory(root,bytes(range(32)))
other = PrivateChatMemory(root,bytes(range(32,64)))
print(json.dumps([same.read(chat), same.read(different), other.read(chat)], ensure_ascii=False))
"""
        proc = subprocess.run([sys.executable,'-c',reader,str(self.root),CHAT,CHAT_2],cwd=HERE,
                              capture_output=True,text=True,timeout=10,check=True)
        self.assertEqual(json.loads(proc.stdout),[
            [{'question':'Dato sintético LAB-74','answer':'Respuesta sintética'}], [], []
        ])

    def test_read_and_write_optins_are_independent_and_scoped(self):
        self.memory.remember(CHAT,'Marcador sintético HELIO','Asistente sintético',consent=True)
        chat = make_chat('qwen3:4b', send=self.send, memory=self.memory)
        chat('Continúe',conversation=CHAT,use_memory=True)
        self.assertEqual([m['role'] for m in self.calls[-1][1]['messages']],['system','user','assistant','user'])
        self.assertIn('HELIO',self.calls[-1][1]['messages'][1]['content'])
        self.assertEqual(len(self.memory.read(CHAT)),1)
        chat('Otro hilo',conversation=CHAT_2,use_memory=True)
        self.assertNotIn('HELIO',str(self.calls[-1][1]))
        self.assertNotIn(CHAT,str(self.calls[-1][1]))
        with self.assertRaises(PermissionError):
            self.memory.forget(CHAT)
        self.assertEqual(self.memory.forget(CHAT,consent=True),1)
        self.assertEqual(self.memory.read(CHAT),[])

    def test_failed_model_never_stores_and_memory_is_bounded(self):
        def bad(path, payload=None):
            if path == '/api/tags':
                return {'models':[{'name':'qwen3:4b'}]}
            return {'done':False}
        with self.assertRaises(ChatUnavailable):
            make_chat('qwen3:4b',send=bad,memory=self.memory)('Consulta',conversation=CHAT,retain=True)
        self.assertFalse(self.memory.path.exists())
        for n in range(MAX_TURNS_PER_THREAD+2):
            self.memory.remember(CHAT,f'Consulta {n}','x'*1100,consent=True)
        history = self.memory.read(CHAT)
        self.assertEqual(len(history),MAX_TURNS_PER_THREAD)
        self.assertEqual(history[0]['question'],'Consulta 2')
        context = self.memory.bounded_context(CHAT)
        self.assertEqual(len(context),4)
        self.assertEqual(len(context[-1]['content']),500)
        with self.assertRaises(ValueError):
            self.memory.read('../other')

    def test_unsafe_storage_is_rejected_without_opening_it(self):
        self.memory.directory.mkdir(mode=0o700)
        foreign=self.root/'unrelated.txt'
        foreign.write_text('No tocar')
        self.memory.path.symlink_to(foreign)
        with self.assertRaises(PermissionError):
            self.memory.read(CHAT)
        with self.assertRaises(PermissionError):
            self.memory.remember(CHAT,'Consulta','No abrir',consent=True)
        self.assertEqual(foreign.read_text(),'No tocar')


if __name__ == '__main__':
    unittest.main()
