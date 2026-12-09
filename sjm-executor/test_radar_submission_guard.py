"""Offline assertions; no portal, credentials, or real submission."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from radar_submission_guard import SingleAttempt

u = 'https://freelancer.ypai.ai/api/jobs/apply'
opening = 'Conversational Speech Contributor'
g = SingleAttempt(u, uuid4(), opening)
assert not g.allow('POST', u)
assert not g.arm(owner_review=False, preexisting_receipt=False)
assert not g.arm(owner_review=True, preexisting_receipt=True)
assert g.arm(owner_review=True, preexisting_receipt=False)
assert not g.allow('GET', u)
assert not g.allow('POST', u+'?x=1')
with ThreadPoolExecutor(max_workers=8) as pool:
    assert sum(pool.map(lambda _: g.allow('POST', u), range(20))) == 1
assert g.outcome(fresh_visible_receipt=True, receipt_opening=opening)['submitted'] is None
g.record_response('POST', u, 200)
assert g.outcome(fresh_visible_receipt=False, receipt_opening=opening)['submitted'] is None
assert g.outcome(fresh_visible_receipt=True, receipt_opening='Other')['submitted'] is None
assert g.outcome(fresh_visible_receipt=True, receipt_opening=opening)['submitted'] is True
g.record_response('POST', u, 200)
assert g.outcome(fresh_visible_receipt=True, receipt_opening=opening)['submitted'] is None
assert not g.allow('POST', u)
assert not g.outcome(fresh_visible_receipt=True, receipt_opening=opening)['automatic_retry_allowed']
print('14 assertions passed; 20 concurrent calls admitted exactly one; no network')
