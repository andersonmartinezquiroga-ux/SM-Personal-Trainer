"""Offline REV512 follow-up: real temporary SQLite, two independent OS processes.
Only the pinned synthetic Speech fixture; no production adapter or network.
Run: python test_speech_receipt_restart.py
"""
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

from speech_receipt_sqlite_lab import SpeechReceiptSQLiteLab, ReservationMismatch, ReceiptConflict

LAB = SpeechReceiptSQLiteLab
FIXTURE = Path(__file__).parent / "fixtures" / "rev240_ypai_speech_shared.json"
WRITER = Path(__file__).parent / "speech_receipt_sqlite_lab.py"
WRITER_BLOB = "bd05a87fdc077066a952257819681673a0b94698"
REFERENCE = "SPEECH-SYNTH-REF-001"
CLAIMED = "2026-12-09T22:00:00+00:00"
IDENTITY = dict(fixture_id=LAB.SPEECH_FIXTURE_ID, fixture_sha256=LAB.SPEECH_FIXTURE_SHA256,
                claim_id=LAB.SPEECH_CLAIM, case_key=LAB.SPEECH_CASE,
                application_url=LAB.SPEECH_URL, role_label=LAB.SPEECH_ROLE)
COUNTS = dict(reservations=1, receipts=1, audits=1, receipt_verified_reservations=1)
SECRET = b"REV506-LOCAL-ONLY-SYNTHETIC-SPEECH-SECRET-NOT-FOR-PRODUCTION"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sign(data):
    return hmac.new(SECRET, canonical(data), hashlib.sha256).hexdigest()


def verify(data, signature):
    return isinstance(signature, str) and hmac.compare_digest(sign(data), signature)


def evidence(reference=REFERENCE):
    body = LAB.RECEIPT_MARKER + "\n" + LAB.CONFIRMATION + "\nApplication ID: " + reference
    data = dict(IDENTITY, receipt_origin=LAB.ORIGIN, employer_reference=reference,
                attempt_started_at="2026-12-09T22:10:00+00:00",
                received_at="2026-12-09T22:10:30+00:00", portal_http_status=200,
                outgoing_post_count=1, receipt_marker=LAB.RECEIPT_MARKER,
                receipt_text=body, receipt_text_sha256=digest(body.encode()))
    return dict(data, evidence_signature=sign(data))


def verify_inputs():
    raw = WRITER.read_bytes()
    assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == WRITER_BLOB
    raw = FIXTURE.read_bytes()
    assert digest(raw) == LAB.SPEECH_FIXTURE_SHA256
    fixture = json.loads(raw)
    for key in ("fixture_id", "case_key", "application_url"):
        assert fixture[key] == IDENTITY[key]
    assert fixture["fixture_mode"] == "synthetic_offline_only"
    assert fixture["network_access"] is False and fixture["submit_allowed"] is False


class TempFileSpeechLab(LAB):
    """Test-only connection change; inherit original schema, reserve and receipt logic."""
    def __init__(self, path, *, create):
        path = Path(path).resolve(strict=False)
        assert path.name == "speech.sqlite" and path.parent.name.startswith("rev240-speech-")
        assert path.parent.parent == Path(tempfile.gettempdir()).resolve()
        assert path.parent.is_dir() and not path.is_symlink()
        if create:
            assert not path.exists()
            path.touch(mode=0o600, exist_ok=False)
        else:
            assert path.is_file() and path.stat().st_size > 0
        self._verify = verify
        self._db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        assert Path(self._db.execute("PRAGMA database_list").fetchone()[2]).resolve() == path
        if create:
            self._db.execute("PRAGMA journal_mode=DELETE")
            self._db.execute("PRAGMA synchronous=FULL")
            self._create_schema()
        assert self._db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    def reserve(self, **identity):
        row = super().reserve(**identity)
        if row["state"] != "reserved":
            raise ReservationMismatch("persisted_receipt_blocks_new_reservation")
        return row

    def persisted_rows(self):
        keys = (IDENTITY["claim_id"], IDENTITY["case_key"], IDENTITY["application_url"])
        rows = {}
        for table in ("reservations", "official_receipts", "receipt_audit"):
            result = self._db.execute(
                f"SELECT * FROM {table} WHERE claim_id=? AND case_key=? AND application_url=?", keys).fetchall()
            assert len(result) == 1
            rows[table] = dict(result[0])
        assert rows["reservations"]["state"] == "receipt_verified"
        assert rows["official_receipts"]["employer_reference"] == REFERENCE
        assert rows["official_receipts"]["receipt_origin"] == "synthetic_fixture"
        assert rows["receipt_audit"]["event"] == "official_receipt_recorded"
        for row in rows.values():
            for key in ("fixture_id", "fixture_sha256", "claim_id", "case_key", "application_url"):
                assert row[key] == IDENTITY[key]
        assert rows["receipt_audit"]["payload_sha256"] == rows["official_receipts"]["payload_sha256"]
        assert rows["receipt_audit"]["evidence_sha256"] == rows["official_receipts"]["evidence_sha256"]
        assert self.counts() == COUNTS
        return rows


def expect_block(error, fn):
    try:
        fn()
    except error as exc:
        return str(exc)
    raise AssertionError("expected rejection: " + error.__name__)


def child(mode, path):
    verify_inputs()
    db = TempFileSpeechLab(path, create=(mode == "write"))
    try:
        if mode == "write":
            db.reserve(**IDENTITY, claimed_at=CLAIMED)
            result = db.record_receipt(evidence())
            assert not result.replayed
            rows = db.persisted_rows()
            assert rows == dict(reservations=result.reservation, official_receipts=result.receipt,
                                receipt_audit=result.audit)
            proof = dict(first_write=True)
        else:
            # First action on existing file: SELECT only. No schema creation, seed or write.
            rows = db.persisted_rows()
            blocked = expect_block(ReservationMismatch, lambda: db.reserve(**IDENTITY, claimed_at=CLAIMED))
            changed_time = expect_block(ReservationMismatch, lambda: db.reserve(
                **IDENTITY, claimed_at="2026-12-09T22:00:01+00:00"))
            changed_uuid = expect_block(ReservationMismatch, lambda: db.reserve(
                **dict(IDENTITY, claim_id="00000000-0000-4000-8000-000000000010"), claimed_at=CLAIMED))
            replay = db.record_receipt(evidence())
            assert replay.replayed
            assert rows == dict(reservations=replay.reservation, official_receipts=replay.receipt,
                                receipt_audit=replay.audit)
            contradiction = expect_block(ReceiptConflict, lambda: db.record_receipt(evidence("SPEECH-SYNTH-REF-002")))
            assert db.persisted_rows() == rows
            proof = dict(same_reservation_blocked=blocked, changed_timestamp_blocked=changed_time,
                         new_uuid_blocked=changed_uuid, identical_receipt_readback_only=True,
                         contradictory_receipt_blocked=contradiction)
        assert db.counts() == COUNTS
        assert db._db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        db.close()
    print(json.dumps(dict(pid=os.getpid(), phase=mode, rows=rows, counts=COUNTS, **proof), sort_keys=True))


def run():
    verify_inputs()
    with tempfile.TemporaryDirectory(prefix="rev240-speech-") as directory:
        path = Path(directory) / "speech.sqlite"
        def execute(mode):
            result = subprocess.run([sys.executable, str(Path(__file__).resolve()), mode, str(path)],
                                    capture_output=True, text=True, check=True, timeout=30)
            return json.loads(result.stdout)
        first = execute("write")  # wait for process exit before starting second process
        before = path.read_bytes()
        assert before.startswith(b"SQLite format 3\0") and len(before) > 4096
        second = execute("recover")
        assert first["pid"] != second["pid"]
        assert first["rows"] == second["rows"]
        assert before == path.read_bytes(), "recovery or duplicate attempt altered SQLite bytes"
        report = dict(result="PASS", fixture_id=IDENTITY["fixture_id"], writer_blob=WRITER_BLOB,
                      python=sys.version.split()[0], sqlite=sqlite3.sqlite_version,
                      sqlite_file_bytes=len(before), sqlite_file_sha256=digest(before),
                      file_unchanged_after_recovery=True, first=first, second=second,
                      portal_calls=0, real_submissions=0)
    assert not path.exists()
    report["temporary_database_removed"] = True
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    if len(sys.argv) == 1:
        run()
    elif len(sys.argv) == 3 and sys.argv[1] in ("write", "recover"):
        child(sys.argv[1], sys.argv[2])
    else:
        raise SystemExit("run without arguments")
