"""Owner-only mission proposal routes; the panel performs authentication first."""
import json
import re
from specialists import catalog

ROUTES = {'ai-mission-roles': set(), 'ai-mission-specialist': {'role','instruction','csv','query','sources','check_id'}, 'ai-mission-inputs': {'instruction','csv','query','sources','check_id'}, 'ai-mission-propose': {'instruction'}, 'ai-mission-list': set(),
          'ai-mission-status': {'id'}, 'ai-mission-approve': {'id'}, 'ai-mission-reject': {'id'}}


def dispatch(planner, action, data):
    if planner is None:
        return 503, {'error':'planner_unavailable'}
    if action == 'ai-mission-roles':
        return 200, {'roles':catalog()}
    if action == 'ai-mission-specialist':
        result=planner.submit_specialist(data['role'],data['instruction'],data['csv'],data['query'],data['sources'],data['check_id'] or None)
        return (503 if result['status']=='runtime_unavailable' else 200), result
    if action == 'ai-mission-inputs':
        result=planner.submit_bound(data['instruction'],data['csv'],data['query'],data['sources'],data['check_id'] or None)
        return (503 if result['status']=='runtime_unavailable' else 200), result
    if action == 'ai-mission-propose':
        result = planner.submit(data['instruction'])
        return (503 if result['status']=='runtime_unavailable' else 200), result
    if action == 'ai-mission-list':
        with planner.worker.tx() as db:
            rows = db.execute("SELECT p.id,p.instruction,p.steps,a.role FROM mission_proposals p LEFT JOIN specialist_assignments a ON p.id=a.proposal_id WHERE p.status='awaiting_approval' ORDER BY p.updated,p.id LIMIT 50").fetchall()
        pending=[]
        for ident,instruction,steps,role in rows:
            item={'id':ident,'instruction':instruction,'steps':json.loads(steps)}
            if role: item['role']=role
            item['roles']=planner.status(ident).get('roles',[])
            pending.append(item)
        return 200, {'pending':pending}
    ident = data['id']
    if not re.fullmatch(r'[a-f0-9]{64}', ident):
        raise ValueError('invalid proposal id')
    current = planner.status(ident)
    if current is None:
        return 404, {'error':'proposal_not_found'}
    if action == 'ai-mission-status':
        return 200, current
    changed = planner.decide(ident, action=='ai-mission-approve')
    return (200 if changed else 409), {'changed':changed,'proposal':planner.status(ident)}
