"""Pure single-attempt state guard; never performs I/O or grants consent.
Construct only after a verified durable backend reservation. A UUID alone
does not prove authorization. Receipt freshness and role identity must be
established by the caller from actual post-click evidence.
"""
from threading import Lock
from uuid import UUID

class SingleAttempt:
    def __init__(self, endpoint, claim_id, opening, *, case_key, application_url):
        if endpoint != 'https://freelancer.ypai.ai/api/jobs/apply':
            raise ValueError('unexpected_endpoint')
        if not isinstance(case_key, str) or not case_key.strip():
            raise ValueError('exact_case_key_required')
        if not isinstance(application_url, str) or not application_url.startswith('https://freelancer.ypai.ai/jobs/openings/'):
            raise ValueError('exact_application_url_required')
        self.endpoint = endpoint
        self.claim = UUID(str(claim_id))
        self.opening = opening
        self.case_key = case_key
        self.application_url = application_url
        self._lock = Lock()
        self._armed = False
        self._attempted = False
        self._response = None

    def arm(self, *, owner_review, preexisting_receipt):
        with self._lock:
            if self._armed or self._attempted or owner_review is not True or preexisting_receipt is not False:
                return False
            self._armed = True
            return True

    def allow(self, method, url):
        with self._lock:
            if not self._armed or self._attempted or method != 'POST' or url != self.endpoint:
                return False
            self._attempted = True
            return True

    def record_response(self, method, url, status):
        with self._lock:
            if self._attempted and method == 'POST' and url == self.endpoint:
                if self._response is not None:
                    self._response = -1
                else:
                    self._response = status if type(status) is int else -1

    def outcome(self, *, fresh_visible_receipt, receipt_opening):
        with self._lock:
            confirmed = (self._attempted and type(self._response) is int and 200 <= self._response < 300
                         and fresh_visible_receipt is True and receipt_opening == self.opening)
            return {'submitted': True if confirmed else None if self._attempted else False,
                    'automatic_retry_allowed': False}
