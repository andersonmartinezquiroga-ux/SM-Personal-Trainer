"""Orchestrate a bounded internal-work handoff without chat messages.

Adapters are not wired in production here. A persisted next stage plus
reservation release must be committed atomically; an unconfirmed commit is
never retried by this module. Only idempotent internal stages are accepted.
Existing external-submission gates remain entirely outside this runner.
"""
from dataclasses import dataclass
from typing import Protocol
from time import monotonic

WORKERS = frozenset(
    [f"radar-{i:02}" for i in range(1, 19)]
    + ["supercerebro", "iglesia", "ia-360", "marketing", "traductor"]
)

@dataclass(frozen=True)
class Work:
    key: str
    stage: str
    token: str
    allows_external_action: bool = False

@dataclass(frozen=True)
class Run:
    saved: tuple[str, ...]
    stop: str

class InternalAdapter(Protocol):
    def reserve_next(self, worker: str, exclude: frozenset[str]) -> Work | None: ...
    def prepare(self, worker: str, work: Work, remaining_seconds: float) -> str: ...
    def commit_and_release(self, worker: str, work: Work, evidence: str) -> bool: ...

def drain(worker: str, adapter: InternalAdapter, *, max_jobs: int = 3,
          budget_seconds: float = 90, clock=monotonic) -> Run:
    if worker not in WORKERS:
        raise ValueError("unknown or excluded destination")
    if not 1 <= max_jobs <= 10 or not 0 < budget_seconds <= 600:
        raise ValueError("invalid run budget")
    deadline = clock() + budget_seconds
    saved: list[str] = []
    while len(saved) < max_jobs:
        if clock() >= deadline:
            return Run(tuple(saved), "budget_expired")
        try:
            work = adapter.reserve_next(worker, frozenset(saved))
        except Exception:
            return Run(tuple(saved), "reservation_uncertain")
        if work is None:
            return Run(tuple(saved), "empty_or_paused")
        if work.allows_external_action or work.stage not in {
            "search_public", "verify_eligibility", "prepare_internal",
            "verify_receipt_readonly", "followup_readonly", "project_internal"
        } or not work.token or not work.key or work.key in saved:
            return Run(tuple(saved), "unsafe_reservation")
        if (work.stage == "project_internal") == worker.startswith("radar-"):
            return Run(tuple(saved), "wrong_worker_lane")
        remaining = deadline - clock()
        if remaining <= 0:
            return Run(tuple(saved), "budget_expired_after_reservation")
        try:
            evidence = adapter.prepare(worker, work, remaining)
            if not isinstance(evidence, str) or not 12 <= len(evidence.strip()) <= 1000:
                return Run(tuple(saved), "evidence_missing")
            if adapter.commit_and_release(worker, work, evidence) is not True:
                return Run(tuple(saved), "commit_uncertain")
        except Exception:
            return Run(tuple(saved), "work_or_commit_uncertain")
        saved.append(work.key)
    return Run(tuple(saved), "job_limit")

if __name__ == "__main__":
    import unittest
    class Mock:
        def __init__(self, *jobs, commit=True):
            self.jobs = list(jobs)
            self.events = []
            self.ok = commit
        def reserve_next(self, worker, exclude):
            self.events.append(("reserve", worker, exclude))
            return self.jobs.pop(0) if self.jobs else None
        def prepare(self, worker, work, remaining_seconds):
            self.events.append(("prepare", work.key))
            return "Synthetic evidence saved by adapter"
        def commit_and_release(self, worker, work, evidence):
            self.events.append(("commit_and_release", work.key))
            return self.ok

    class Test(unittest.TestCase):
        def job(self, key): return Work(key, "prepare_internal", "t-" + key)
        def test_scope(self):
            self.assertEqual(len(WORKERS), 23)
            self.assertTrue(all(f"radar-{i:02}" in WORKERS for i in range(1,19)))
            with self.assertRaises(ValueError): drain("auxiliary-01", Mock())
        def test_continues_after_confirmed_commit(self):
            a = Mock(self.job("A"), self.job("B"))
            self.assertEqual(drain("radar-03", a).saved, ("A", "B"))
            self.assertEqual(a.events[2:4],
                 [("commit_and_release", "A"), ("reserve", "radar-03", frozenset({"A"}))])
        def test_duplicate_never_prepared(self):
            a = Mock(self.job("A"), self.job("A"))
            self.assertEqual(drain("radar-02", a).stop, "unsafe_reservation")
            self.assertEqual(a.events.count(("prepare", "A")), 1)
        def test_uncertain_commit_stops_prior_to_reservation(self):
            a = Mock(self.job("A"), self.job("B"), commit=False)
            self.assertEqual(drain("radar-02", a), Run((), "commit_uncertain"))
            self.assertEqual(len(a.events), 3)
        def test_never_sends_externally(self):
            a = Mock(Work("A", "send", "token", True))
            self.assertEqual(drain("radar-02", a).stop, "unsafe_reservation")
            self.assertEqual(len(a.events), 1)
        def test_projects_have_own_lane(self):
            a = Mock(Work("V", "project_internal", "video"))
            self.assertEqual(drain("marketing", a).saved, ("V",))
            self.assertEqual(drain("traductor", Mock(self.job("A"))).stop, "wrong_worker_lane")
        def test_empty_does_not_spin(self):
            a = Mock()
            self.assertEqual(drain("radar-01", a).stop, "empty_or_paused")
            self.assertEqual(len(a.events), 1)
    unittest.main(verbosity=2)
