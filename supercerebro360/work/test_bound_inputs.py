import hashlib
import http.client
import json
import tempfile
import threading
import unittest
from bound_inputs import bundle_inputs, bind_plan, local_bound_proposer, explicit_stage_count
from deliverables import read_verified
from local_planner import Console
from mission_planner import MissionPlanner, parse_plan
from mission_service import Scheduler
from missions import Missions
from planner import Planner
from work01 import Worker
from work_panel import make_server

CSV='concepto,valor\nA,10\nB,20'
QUERY='evidencia'
SOURCES=[{'id':'a','text':'Guardar evidencia.\nOtra linea.'}]
RAW='{"steps":[{"tool":"data_report"},{"tool":"research"}]}'

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name)
    def test_bind_exact(self):
        b=bundle_inputs(CSV,QUERY,SOURCES)
        self.assertEqual(bind_plan(RAW,b),list(b.values()))
    def test_reject_invented_missing_repeated(self):
        b=bundle_inputs(CSV,'',[])
        for raw in ['{"steps":[{"tool":"data_report","csv":"fake"}]}','{"steps":[{"tool":"research"}]}','{"steps":[{"tool":"data_report"},{"tool":"data_report"}]}','{"steps":[{"tool":"calculator","operation":"sum"}]}','{"steps":[{"tool":"data_report","tool":"research"}]}']:
            with self.subTest(raw=raw),self.assertRaises(ValueError):bind_plan(raw,b)
        with self.assertRaises(ValueError):parse_plan(RAW)
    def test_diagnostic_input_is_bound_not_model_supplied(self):
        check_id='0123456789abcdef0123456789abcdef'
        bundle=bundle_inputs('','',[],check_id)
        self.assertEqual(bundle['workspace_diagnostic'],
                         {'tool':'workspace_diagnostic','check_id':check_id})
        raw='{"steps":[{"tool":"workspace_diagnostic"}]}'
        self.assertEqual(bind_plan(raw,bundle),[bundle['workspace_diagnostic']])
        with self.assertRaises(ValueError):
            bundle_inputs('','',[],'not-a-check-id')
        with self.assertRaises(ValueError):
            bind_plan('{"steps":[{"tool":"workspace_diagnostic","check_id":"'+check_id+'"}]}',bundle)

    def test_model_only_receives_metadata(self):
        sent=[]
        def send(path,payload=None):
            if path=='/api/tags':return {'models':[{'name':'qwen3:4b'}]}
            sent.append(payload);return {'done':True,'message':{'content':RAW}}
        p=MissionPlanner(self.w,lambda _: '{}',local_bound_proposer('qwen3:4b',send=send))
        r=p.submit_bound('Analiza y busca',CSV,QUERY,SOURCES)
        self.assertEqual(r['status'],'awaiting_approval');self.assertEqual(len(sent),1)
        self.assertNotIn(CSV,json.dumps(sent));self.assertNotIn(SOURCES[0]['text'],json.dumps(sent));self.assertNotIn(QUERY,json.dumps(sent))
    def test_dedup_and_no_execution_before_approval(self):
        p=MissionPlanner(self.w,lambda _: '{}',lambda *_:RAW)
        r=p.submit_bound('Analiza',CSV,QUERY,SOURCES)
        self.assertEqual(r,p.submit_bound('Analiza',CSV,QUERY,SOURCES));self.assertNotEqual(r['id'],p.submit_bound('Analiza',CSV+'\nC,30',QUERY,SOURCES)['id'])
        s=Scheduler(self.w);self.assertEqual(s.active(),[]);self.assertIsNone(s.cycle());self.assertTrue(p.decide(r['id'],True))
        mid=p.status(r['id'])['mission_id']
        for _ in range(8):s.cycle()
        state=p.missions.status(mid);self.assertEqual(state['status'],'complete');self.assertEqual(state['verified_steps'],2)
        reports=[json.loads(read_verified(self.w,x['job_id'])[1]) for x in state['steps']]
        self.assertEqual(reports[0]['columns'][1]['sum'],'30');self.assertEqual(reports[1]['sources'][0]['sha256'],hashlib.sha256(SOURCES[0]['text'].encode()).hexdigest());self.assertEqual(reports[1]['matches'][0]['excerpt'],'Guardar evidencia.');self.assertFalse(reports[1]['external_verification'])
    def test_bad_bundle_and_rejection(self):
        p=MissionPlanner(self.w,lambda _: '{}',lambda *_:RAW)
        with self.assertRaises(ValueError):p.submit_bound('x','','',[])
        with self.assertRaises(ValueError):p.submit_bound('x',CSV,QUERY,[])
        r=p.submit_bound('x',CSV,'',[]);self.assertEqual(r['status'],'blocked');self.assertFalse(p.decide(r['id'],True))
    def test_literal_mismatch(self):
        p=MissionPlanner(self.w,lambda _: '{}',lambda *_:RAW)
        r=p.submit_bound('Crea página titulada "Exacto"',CSV,QUERY,SOURCES)
        self.assertEqual(r['status'],'blocked')
    def test_explicit_count_and_retry(self):
        self.assertEqual(explicit_stage_count('Una sola etapa.'),1)
        self.assertEqual(explicit_stage_count('Exactamente dos etapas.'),2)
        self.assertIsNone(explicit_stage_count('Analiza los datos.'))
        calls=[];wrong='{"steps":[{"tool":"data_report"},{"tool":"calculator","operation":"sum"}]}'
        right='{"steps":[{"tool":"data_report"}]}'
        def send(path,payload=None):
            if path=='/api/tags':return {'models':[{'name':'qwen3:4b'}]}
            calls.append(payload);return {'done':True,'message':{'content':wrong if len(calls)==1 else right}}
        p=MissionPlanner(self.w,lambda _: '{}',local_bound_proposer('qwen3:4b',send=send))
        r=p.submit_bound('Analiza CSV. Una etapa.',CSV,'',[])
        self.assertEqual(r['status'],'awaiting_approval');self.assertEqual(len(calls),2)
        self.assertEqual(calls[0]['format']['properties']['steps']['maxItems'],1)
        self.assertEqual(len(r['steps']),1)
        p=MissionPlanner(self.w,lambda _: '{}',lambda *_:wrong)
        r=p.submit_bound('Analiza la tabla. Una sola etapa.',CSV,'',[])
        self.assertEqual(r['status'],'blocked');self.assertFalse(p.decide(r['id'],True))
    def test_http_auth_and_execution(self):
        p=MissionPlanner(self.w,lambda _: '{}',lambda *_:RAW);token='x'*32
        with make_server(self.w,Planner(self.w),Console(self.w,lambda _: '{}'),token,missions=Missions(self.w),mission_planner=p) as server:
            th=threading.Thread(target=server.serve_forever);th.start()
            try:
                def call(action,data,auth=True):
                    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                    try:
                        c.request('POST','/api/'+action,json.dumps(data),{'Authorization':'Bearer '+token} if auth else {})
                        r=c.getresponse();return r.status,json.loads(r.read())
                    finally:c.close()
                body={'instruction':'Analiza y busca','csv':CSV,'query':QUERY,'sources':SOURCES,'check_id':''}
                self.assertEqual(call('ai-mission-inputs',body,False)[0],401)
                code,r=call('ai-mission-inputs',body);self.assertEqual(code,200);self.assertEqual(r['status'],'awaiting_approval')
                self.assertEqual(call('ai-mission-approve',{'id':r['id']},False)[0],401)
                code,decision=call('ai-mission-approve',{'id':r['id']});self.assertEqual(code,200)
                s=Scheduler(self.w)
                for _ in range(8):s.cycle()
                self.assertEqual(call('mission-status',{'id':decision['proposal']['mission_id']})[1]['status'],'complete')
            finally:server.shutdown();th.join()

if __name__=='__main__':unittest.main()
