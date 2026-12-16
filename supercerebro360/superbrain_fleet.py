"""Laboratory fleet identity adapter. Ten logical instances, NOT deployed workers.

Reuse one LabService and its shared provider quota. Each instance has the full
service interface, not merely a specialist prompt. Memory/retrieval are scoped
by authenticated owner, app and instance. No external actions or network
providers are authorized by this module. It does not create a second job queue.
"""
import hashlib
import json
import threading

INSTANCE_IDS = tuple(f"SC-{n:02d}" for n in range(1, 11))

class SuperbrainFleet:
    def __init__(self, service, *, max_parallel=1):
        if type(max_parallel) is not int or not 1 <= max_parallel <= 2:
            raise ValueError("lab concurrency must be between 1 and 2")
        self._service = service
        self._slots = threading.BoundedSemaphore(max_parallel)

    @staticmethod
    def scope(owner, instance):
        # The caller must supply a server-authenticated owner, never a client claim.
        if not isinstance(owner, str) or owner != owner.strip() or not owner.strip() or len(owner) > 256:
            raise ValueError("invalid authenticated owner")
        if instance not in INSTANCE_IDS:
            raise ValueError("unknown superbrain")
        raw = json.dumps([owner, instance], ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
        return "sjm-fleet-v1:" + hashlib.sha256(raw).hexdigest()

    def run(self, owner, instance, app, question):
        scope = self.scope(owner, instance)
        if app not in ("ia360", "kairos360"):
            raise ValueError("invalid application")
        if not isinstance(question, str) or not question.strip() or len(question) > 1500:
            raise ValueError("invalid question")
        if not self._slots.acquire(blocking=False):
            return {"instance_id": instance, "status": "busy",
                    "deployment_verified": False, "executed_actions": []}
        try:
            result = self._service.run(scope, app, question,
                                       allow_external=False, private=True)
            return {**result, "instance_id": instance,
                    "deployment_verified": False, "executed_actions": []}
        finally:
            self._slots.release()

    def catalog(self):
        return [{"instance_id": i, "status": "lab_identity",
                 "deployment_verified": False} for i in INSTANCE_IDS]
