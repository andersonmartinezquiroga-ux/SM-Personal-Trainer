"""Isolated Radar end-to-end rehearsal, not a deployable adapter.

Set RADAR_CONSUMER_FIXTURES to the diagnostics directory of commit
7a8f7b96534d3b83112a7af88ccdff5ea9032ed6, alongside the exact test fixture.
The queue uses a temporary SQLite file. Submission is NOT implemented;
a synthetic writer readback seeds the receipt stage. PostgreSQL writer
atomicity is covered separately in CI, not by this rehearsal.
"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

from radar_cloud_continuation_candidate import Work, drain

sys.path.insert(0, os.environ["RADAR_CONSUMER_FIXTURES"])
from rev240_motion_postgres_followup_consumer import (
    consume_motion_postgres_followup, validate_motion_writer_readback,
)
from test_rev240_motion_postgres_followup_consumer import (
    FixtureMotionIdentityAdapter, synthetic_message, synthetic_writer_readback,
)

ORDER = (
    ("1-source", "search_public"), ("2-eligibility", "verify_eligibility"),
    ("3-draft", "prepare_internal"), ("4-receipt", "verify_receipt_readonly"),
    ("5-followup", "followup_readonly"), ("6-next-case", "search_public"),
)

class Rehearsal:
    def __init__(self, db, *, receipt=None, identity=None, lose_ack=False):
        self.db, self.receipt, self.identity = db, receipt, identity
        self.lose_ack = lose_ack
        self.inspected = []

    def reserve_next(self, worker, exclude):
        assert worker == "radar-01"
        saved = {x[0] for x in self.db.execute("select step from events")}
        for key, stage in ORDER:
            if key not in saved:
                assert key not in exclude
                return Work(key, stage, "fixture-" + key)

    def prepare(self, worker, job, remaining_seconds):
        assert remaining_seconds > 0
        self.inspected.append(job.key)
        seen = {x[0] for x in self.db.execute("select step from events")}
        if job.key == "4-receipt":
            assert "3-draft" in seen
            proof = validate_motion_writer_readback(self.receipt)
            return "Synthetic receipt validated: " + proof["claim_id"]
        if job.key == "5-followup":
            assert "4-receipt" in seen
            result = consume_motion_postgres_followup(
                self.receipt, synthetic_message(self.receipt), self.identity
            )
            assert result["synthetic_only"] and not result["production_followup_allowed"]
            assert result["portal_calls"] == result["notifications_created"] == 0
            return "Synthetic follow-up: " + result["reply_type"]
        if job.key == "6-next-case":
            assert "5-followup" in seen
        return "Synthetic completed stage: " + job.stage

    def commit_and_release(self, worker, job, evidence):
        with self.db:
            self.db.execute("insert into events values (?,?)", (job.key, evidence))
        return not (self.lose_ack and job.key == "3-draft")

def setup(path):
    conn = sqlite3.connect(path)
    conn.execute("create table events(step text primary key, evidence text not null)")
    return conn

with tempfile.TemporaryDirectory(prefix="radar-isolated-") as tmp:
    state = Path(tmp) / "queue.sqlite"
    db = setup(state)
    first = Rehearsal(db, lose_ack=True)
    outcome = drain("radar-01", first, max_jobs=6)
    assert outcome.stop == "commit_uncertain" and len(first.inspected) == 3
    db.close()
    db = sqlite3.connect(state)
    missing = Rehearsal(db)
    outcome = drain("radar-01", missing, max_jobs=6)
    assert outcome.stop == "work_or_commit_uncertain" and missing.inspected == ["4-receipt"]
    good_receipt = synthetic_writer_readback()
    missing_identity = Rehearsal(db, receipt=good_receipt)
    outcome = drain("radar-01", missing_identity, max_jobs=6)
    assert outcome.stop == "work_or_commit_uncertain" and missing_identity.inspected == ["4-receipt", "5-followup"]
    assert db.execute("select count(*) from events").fetchone()[0] == 4
    db.close()
    db = sqlite3.connect(state)
    ready = Rehearsal(db, receipt=good_receipt, identity=FixtureMotionIdentityAdapter())
    assert drain("radar-01", ready, max_jobs=6).saved == ("5-followup", "6-next-case")
    assert drain("radar-01", ready, max_jobs=6).stop == "empty_or_paused"
    assert tuple(x[0] for x in db.execute("select step from events order by rowid")) == tuple(k for k,_ in ORDER)
    db.close()
print("PASS: six stages; fresh connections; no duplicate; missing receipt/identity blocked; zero external sends")
