"""Isolated synthetic integration. No browser, HTTP, real case or real receipt."""
import json
import sqlite3
import tempfile
from pathlib import Path
from uuid import UUID
from radar_submission_flow import prepare_reserved_attempt, finalize_attempt

ENDPOINT = "https://freelancer.ypai.ai/api/jobs/apply"
CLAIM = "00000000-0000-4000-8000-000000000240"
OPENING = "SYNTHETIC REV240"

def run():
    with tempfile.TemporaryDirectory() as directory:
        dbpath = Path(directory) / "isolated.sqlite"
        db = sqlite3.connect(dbpath)
        db.executescript("CREATE TABLE claims(case_key TEXT PRIMARY KEY, claim TEXT UNIQUE); CREATE TABLE receipts(claim TEXT PRIMARY KEY, evidence TEXT);")
        calls = []
        def reserve():
            try:
                with db:
                    db.execute("INSERT INTO claims VALUES (?,?)", ("TEST_ONLY_240", CLAIM))
            except sqlite3.IntegrityError:
                raise ValueError("duplicate_reservation") from None
            return CLAIM
        def save(receipt):
            assert receipt == {"claim_id": CLAIM, "opening": OPENING}
            with db:
                db.execute("INSERT INTO receipts VALUES (?,?)", (CLAIM, json.dumps(dict(receipt, simulated=True))))
            return True
        def prepare(**changes):
            args = dict(endpoint=ENDPOINT, opening=OPENING, form_verified=True,
                        adapter_verified=True, preexisting_receipt=False,
                        revalidate=lambda: True, reserve=reserve)
            args.update(changes)
            return prepare_reserved_attempt(**args)
        for changes in ({"form_verified":False}, {"adapter_verified":False},
                        {"revalidate":lambda:False}, {"preexisting_receipt":True},
                        {"endpoint":"https://example.invalid"}):
            try:
                prepare(**changes)
            except ValueError:
                pass
            else:
                raise AssertionError("preflight must fail closed")
        assert db.execute("SELECT count(*) FROM claims").fetchone()[0] == 0
        guard = prepare()
        assert not guard.allow("GET", ENDPOINT)
        assert guard.allow("POST", ENDPOINT)
        calls.append("SIMULATED_POST_ONLY")
        guard.record_response("POST", ENDPOINT, 200)
        result = finalize_attempt(guard, fresh_visible_receipt=True, receipt_opening=OPENING,
                                  save_receipt=save)
        assert result == {"submitted":True, "automatic_retry_allowed":False, "receipt_saved":True}
        assert not guard.allow("POST", ENDPOINT)
        db.close()
        db = sqlite3.connect(dbpath)
        try:
            prepare()
        except ValueError as exc:
            assert str(exc) == "duplicate_reservation"
        else:
            raise AssertionError("retry after reconnect must be blocked")
        receipt = json.loads(db.execute("SELECT evidence FROM receipts").fetchone()[0])
        assert receipt["simulated"] is True
        assert db.execute("SELECT count(*) FROM receipts").fetchone()[0] == 1
        assert len(calls) == 1
        db.close()
        print(json.dumps({"simulated_sends":len(calls), "persisted_simulated_receipts":1,
                          "retry_blocked_same_process":True, "retry_blocked_after_reconnect":True,
                          "negative_preflight_cases":5, "external_sends":0, "claim_id":CLAIM}))
if __name__ == "__main__":
    run()
