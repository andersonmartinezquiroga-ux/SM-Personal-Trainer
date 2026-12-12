import json
import http.client
import threading
import tempfile
import unittest
from mission_planner import MissionPlanner, local_proposer
from bound_inputs import local_bound_proposer
from mission_service import Scheduler
from specialists import catalog
from work01 import Worker
from deliverables import read_verified
from mission_panel import dispatch
from work_panel import make_server
from planner import Planner
from local_planner import Console
from missions import Missions

PAGE='{"steps":[{"tool":"static_page","title":"SJM","description":"Prueba"}]}'
CALC='{"steps":[{"tool":"calculator","operation":"sum"}]}'
DATA='{"steps":[{"tool":"data_report"}]}'

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=Worker(self.tmp.name)
    def test_catalog(self):
        self.assertEqual(len(catalog()),8);self.assertEqual(catalog()[5]['status'],'manual_diagnostic')
    def test_restricted_role(self):
        p=MissionPlanner(self.w,lambda _:CALC)
        r=p.submit_specialist('04','Crea calculadora');self.assertEqual(r['status'],'blocked');self.assertFalse(p.decide(r['id'],True))
        self.assertEqual(Scheduler(self.w).active(),[])
    def test_persistent_assignment_and_dedup(self):
        p=MissionPlanner(self.w,lambda _:PAGE)
        r=p.submit_specialist('04','Crea una página');self.assertEqual(r['role'],'04')
        self.assertEqual(p.submit_specialist('04','Crea una página'),r)
        self.assertNotEqual(p.submit_specialist('01','Crea una página')['id'],r['id'])
        q=MissionPlanner(Worker(self.tmp.name),lambda _:self.fail('duplicate generation'))
        self.assertEqual(q.submit_specialist('04','Crea una página'),r)
        self.assertEqual(dispatch(q,'ai-mission-list',{})[1]['pending'][0]['role'],'04')
    def test_approval_rechecks_role(self):
        p=MissionPlanner(self.w,lambda _:PAGE);r=p.submit_specialist('04','Crea página')
        with self.w.tx() as db: db.execute('UPDATE mission_proposals SET steps=? WHERE id=?',(json.dumps(json.loads(CALC)['steps']),r['id']))
        with self.assertRaises(ValueError):p.decide(r['id'],True)
        self.assertEqual(Scheduler(self.w).active(),[])
    def test_bound_execution(self):
        p=MissionPlanner(self.w,lambda _:PAGE,lambda *_:DATA)
        r=p.submit_specialist('05','Analiza CSV. Una etapa.',csv='x\n10\n20')
        self.assertEqual(r['role'],'05');self.assertEqual(Scheduler(self.w).active(),[])
        self.assertTrue(p.decide(r['id'],True));mid=p.status(r['id'])['mission_id'];s=Scheduler(self.w)
        for _ in range(5):s.cycle()
        state=p.missions.status(mid);self.assertEqual(state['status'],'complete')
        self.assertEqual(json.loads(read_verified(self.w,state['steps'][0]['job_id'])[1])['columns'][0]['sum'],'30')
    def test_unavailable_and_wrong_inputs(self):
        p=MissionPlanner(self.w,lambda _:PAGE)
        for role in ('06','99','02'):
            with self.assertRaises(ValueError):p.submit_specialist(role,'x')
        with self.assertRaises(ValueError):p.submit_specialist('04','x',csv='x\n1')
    def test_role_route(self):
        p=MissionPlanner(self.w,lambda _:PAGE)
        code,r=dispatch(p,'ai-mission-specialist',{'role':'04','instruction':'Crea página','csv':'','query':'','sources':[],'check_id':''})
        self.assertEqual(code,200);self.assertEqual(r['role'],'04');self.assertEqual(r['status'],'awaiting_approval')

    def test_role06_read_only_diagnostic_with_bound_id(self):
        check_id='0123456789abcdef0123456789abcdef'
        def send(path,payload=None):
            if path=='/api/tags':return {'models':[{'name':'qwen3:4b'}]}
            self.assertEqual(payload['messages'][-1]['role'],'user')
            return {'done':True,'done_reason':'stop',
                    'message':{'content':'{"steps":[{"tool":"workspace_diagnostic"}]}'}}
        p=MissionPlanner(self.w,lambda _: '{}',local_bound_proposer('qwen3:4b',send=send))
        code,proposal=dispatch(p,'ai-mission-specialist',{
            'role':'06','instruction':'Genera un diagnóstico de solo lectura. Una etapa.',
            'csv':'','query':'','sources':[],'check_id':check_id
        })
        self.assertEqual(code,200)
        self.assertEqual(proposal['status'],'awaiting_approval')
        self.assertEqual(proposal['roles'],['06'])
        self.assertEqual(proposal['steps'],[{'tool':'workspace_diagnostic','check_id':check_id}])
        self.assertEqual(Scheduler(self.w).active(),[])
        self.assertTrue(p.decide(proposal['id'],True))
        mission=p.status(proposal['id'])['mission_id']
        scheduler=Scheduler(self.w)
        for _ in range(4):scheduler.cycle()
        state=p.missions.status(mission)
        self.assertEqual(state['status'],'complete')
        self.assertEqual(state['roles'],['06'])
        self.assertIsNotNone(read_verified(self.w,state['steps'][0]['job_id']))

    def test_structured_specialist_retry(self):
        calls=[]
        def send(path,payload=None):
            if path=='/api/tags':return {'models':[{'name':'qwen3:4b'}]}
            calls.append(payload)
            return {'done':True,'message':{'content':PAGE if len(calls)==1 else CALC}}
        p=MissionPlanner(self.w,local_proposer('qwen3:4b',send=send))
        # Role 08 has calculator but not static_page.
        r=p.submit_specialist('08','Crea una calculadora de suma. Una etapa.')
        self.assertEqual(r['status'],'awaiting_approval');self.assertEqual(r['steps'],json.loads(CALC)['steps'])
        self.assertEqual(len(calls),2)
        schema=calls[0]['format']['properties']['steps']
        self.assertEqual(schema['maxItems'],1)
        self.assertEqual(len(schema['items']['anyOf']),1)
        self.assertEqual(Scheduler(self.w).active(),[])

    def test_multistage_alternate_format(self):
        calls=[]
        expected=[{'tool':'calculator','operation':'multiply'},{'tool':'static_page','title':'SJM','description':'Automatización'}]
        def send(path,payload=None):
            if path=='/api/tags':return {'models':[{'name':'qwen3:4b'}]}
            calls.append(payload)
            return {'done':True,'message':{'content':CALC if len(calls)==1 else json.dumps({'steps':expected})}}
        p=MissionPlanner(self.w,local_proposer('qwen3:4b',send=send))
        r=p.submit_specialist('03','Primero multiplicación y después página titulada "SJM" con descripción "Automatización". Dos etapas.')
        self.assertEqual(r['steps'],expected);self.assertEqual(r['status'],'awaiting_approval')
        self.assertEqual(calls[0]['format'],'json');self.assertEqual(calls[1]['format']['properties']['steps']['maxItems'],2)
        self.assertEqual(Scheduler(self.w).active(),[])
    def test_calculator_schema_and_retry_follow_explicit_intent(self):
        for role,word,operation in (('01','multiplicación','multiply'),('03','suma','sum')):
            calls=[]
            expected=[{'tool':'calculator','operation':operation}]
            def send(path,payload=None):
                if path=='/api/tags': return {'models':[{'name':'qwen3:4b'}]}
                calls.append(payload)
                raw=PAGE if len(calls)==1 else json.dumps({'steps':expected})
                return {'done':True,'message':{'content':raw}}
            p=MissionPlanner(self.w,local_proposer('qwen3:4b',send=send))
            actual=p.submit_specialist(role,'Una etapa: crea una calculadora de '+word+'.')
            self.assertEqual(actual['status'],'awaiting_approval')
            self.assertEqual(actual['steps'],expected)
            self.assertEqual(len(calls),2)
            schema=calls[0]['format']['properties']['steps']
            self.assertEqual(schema['minItems'],1)
            self.assertEqual(schema['maxItems'],1)
            options=schema['items']['anyOf']
            self.assertEqual([x['properties']['tool']['enum'] for x in options],[['calculator']])
            self.assertEqual(options[0]['properties']['operation']['enum'],[operation])
        self.assertEqual(Scheduler(self.w).active(),[])

    def test_explicit_wrong_operation_fails_closed_even_for_custom_proposer(self):
        p=MissionPlanner(self.w,lambda _:CALC)
        result=p.submit_specialist('01','Una etapa: crea una calculadora de multiplicación.')
        self.assertEqual(result['status'],'blocked')
        self.assertFalse(p.decide(result['id'],True))
        self.assertEqual(Scheduler(self.w).active(),[])

    def test_calculator_mention_in_page_does_not_force_calculator(self):
        p=MissionPlanner(self.w,lambda _:PAGE)
        result=p.submit_specialist('01','Una etapa: crea una página para documentar la calculadora.')
        self.assertEqual(result['status'],'awaiting_approval')
        self.assertEqual(result['steps'],json.loads(PAGE)['steps'])

    def test_unsupported_direct_calculator_is_blocked_without_model_call(self):
        calls=[]
        def send(path,payload=None):
            if path=='/api/tags':return {'models':[{'name':'qwen3:4b'}]}
            calls.append(payload);return {'done':True,'message':{'content':CALC}}
        p=MissionPlanner(self.w,local_proposer('qwen3:4b',send=send))
        r=p.submit_specialist('04','Crea una calculadora. Una etapa.')
        self.assertEqual(r['status'],'blocked');self.assertEqual(len(calls),0);self.assertFalse(p.decide(r['id'],True))
        self.assertEqual(Scheduler(self.w).active(),[])

    def test_http(self):
        p=MissionPlanner(self.w,lambda _:PAGE);token='x'*32
        with make_server(self.w,Planner(self.w),Console(self.w,lambda _: '{}'),token,missions=Missions(self.w),mission_planner=p) as server:
            th=threading.Thread(target=server.serve_forever);th.start()
            def call(action,body,auth=True):
                c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                try:
                    c.request('POST','/api/'+action,json.dumps(body),{'Authorization':'Bearer '+token} if auth else {})
                    r=c.getresponse();return r.status,json.loads(r.read())
                finally:c.close()
            try:
                body={'role':'04','instruction':'Crea página','csv':'','query':'','sources':[],'check_id':''}
                self.assertEqual(call('ai-mission-roles',{},False)[0],401)
                self.assertEqual(len(call('ai-mission-roles',{})[1]['roles']),8)
                self.assertEqual(call('ai-mission-specialist',body,False)[0],401)
                code,r=call('ai-mission-specialist',body);self.assertEqual(code,200);self.assertEqual(r['role'],'04')
                self.assertEqual(call('ai-mission-approve',{'id':r['id']},False)[0],401)
                self.assertEqual(Scheduler(self.w).active(),[])
                code,d=call('ai-mission-approve',{'id':r['id']});self.assertEqual(code,200)
                s=Scheduler(self.w)
                for _ in range(4):s.cycle()
                self.assertEqual(p.missions.status(d['proposal']['mission_id'])['status'],'complete')
            finally:server.shutdown();th.join()

if __name__=='__main__':unittest.main()
