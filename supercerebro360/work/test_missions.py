import tempfile
import unittest
from pathlib import Path
from missions import Missions
from work01 import Worker

STEPS=[{'tool':'static_page','title':'SJM','description':'Misión comprobada'}, {'tool':'calculator','operation':'sum'}, {'tool':'research','query':'evidencia','sources':[{'id':'a','text':'Guardar evidencia.'}]}]

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name);self.m=Missions(self.w)
    def test_three_steps(self):
        i=self.m.submit(STEPS,approved=True)
        for _ in range(8):
            state=self.m.tick(i)
            if state['status']=='complete':break
        self.assertEqual(state['status'],'complete');self.assertEqual(state['verified_steps'],3)
        self.assertEqual([s['execution']['status'] for s in state['steps']],['complete']*3)
    def test_order(self):
        i=self.m.submit(STEPS,approved=True);s=self.m.advance(i)
        self.assertEqual(s['steps'][0]['execution']['status'],'queued');self.assertIsNone(s['steps'][1]['execution'])
    def test_restart(self):
        i=self.m.submit(STEPS,approved=True);self.m.tick(i);m=Missions(Worker(self.tmp.name))
        self.assertEqual(m.status(i)['verified_steps'],1)
        for _ in range(8):m.tick(i)
        self.assertEqual(m.status(i)['status'],'complete');self.assertEqual(m.status(i)['steps'][0]['execution']['attempts'],1)
    def test_duplicate(self):
        self.assertEqual(self.m.submit(STEPS,approved=True),self.m.submit(STEPS,approved=True))
    def test_tampered_previous(self):
        i=self.m.submit(STEPS,approved=True);s=self.m.tick(i)
        (Path(self.tmp.name)/s['steps'][0]['execution']['evidence']['path']).write_text('altered')
        self.assertEqual(self.m.advance(i)['status'],'blocked');self.assertIsNone(self.m.status(i)['steps'][1]['execution'])
    def test_unsupported(self):
        with self.assertRaises(ValueError):self.m.submit([{'tool':'shell','command':'anything'}],approved=True)
    def test_cancelled(self):
        i=self.m.submit(STEPS,approved=True);s=self.m.advance(i);self.w.control(s['steps'][0]['job_id'],'cancel');self.assertEqual(self.m.advance(i)['status'],'blocked')
    def test_no_repeat_completed(self):
        i=self.m.submit(STEPS[:1],approved=True);self.m.tick(i);self.m.tick(i)
        self.assertEqual(self.m.status(i)['steps'][0]['execution']['attempts'],1)

if __name__=='__main__':unittest.main()
