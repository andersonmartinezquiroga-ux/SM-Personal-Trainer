"""In-memory transactional writer for one synthetic YPAI Speech fixture.

TEST LAB ONLY: no HTTP/Supabase client, no filesystem persistence, no applicant
fields, and no production route. The verifier is injected by the isolated tests.
"""
import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID


class ReceiptLabError(ValueError):
    pass


class ReservationMismatch(ReceiptLabError):
    pass


class EvidenceRejected(ReceiptLabError):
    pass


class ReceiptConflict(ReceiptLabError):
    pass


class InjectedWriteFailure(RuntimeError):
    pass


@dataclass(frozen=True)
class ReceiptReadback:
    reservation: dict
    receipt: dict
    audit: dict
    replayed: bool


def _utc(value, field):
    if not isinstance(value, str):
        raise EvidenceRejected(field + "_missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise EvidenceRejected(field + "_invalid") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise EvidenceRejected(field + "_must_be_timezone_aware")
    return parsed.astimezone(timezone.utc)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _sha256(value):
    return hashlib.sha256(value).hexdigest()


def _row(cursor):
    item = cursor.fetchone()
    if item is None:
        return None
    return {column[0]: item[index] for index, column in enumerate(cursor.description)}


class SpeechReceiptSQLiteLab:
    """Single-connection :memory: writer restricted to the common Speech fixture."""

    SPEECH_FIXTURE_ID = "SJM-REV240-YPAI-SPEECH-001"
    SPEECH_FIXTURE_SHA256 = "fbb1c2dc1dc837ebc500807111cd42652dd06d69b251af38fbf72471cc78a639"
    # UUIDv5 generated only for this local reservation; the shared JSON fixture has no claim UUID.
    SPEECH_CLAIM = "c4c1b396-2d9b-58ca-9215-31871995bec6"
    SPEECH_CASE = "radar240:synthetic:ypai-speech:shared-001"
    SPEECH_URL = "https://freelancer.ypai.ai/jobs/openings/conversational-speech-contributor-co"
    SPEECH_ROLE = "Conversational Speech Contributor"
    RECEIPT_MARKER = "Application received"
    CONFIRMATION = "Thank you for applying for Conversational Speech Contributor."
    ORIGIN = "synthetic_fixture"

    def __init__(self, *, evidence_verifier):
        if not callable(evidence_verifier):
            raise ValueError("test_only_evidence_verifier_required")
        self._verify = evidence_verifier
        self._db = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        db_path = self._db.execute("PRAGMA database_list").fetchone()[2]
        if db_path not in (None, ""):
            raise RuntimeError("in_memory_database_required")
        self._create_schema()

    def close(self):
        self._db.close()

    def _create_schema(self):
        self._db.executescript("""
        CREATE TABLE reservations (
            fixture_id TEXT NOT NULL,
            fixture_sha256 TEXT NOT NULL,
            claim_id TEXT NOT NULL,
            case_key TEXT NOT NULL,
            application_url TEXT NOT NULL,
            role_label TEXT NOT NULL,
            claimed_at TEXT NOT NULL,
            state TEXT NOT NULL CHECK (state IN ('reserved','receipt_verified')),
            PRIMARY KEY (claim_id),
            UNIQUE (case_key, application_url),
            UNIQUE (claim_id, case_key, application_url)
        );
        CREATE TABLE official_receipts (
            fixture_id TEXT NOT NULL,
            fixture_sha256 TEXT NOT NULL,
            claim_id TEXT NOT NULL,
            case_key TEXT NOT NULL,
            application_url TEXT NOT NULL,
            role_label TEXT NOT NULL,
            receipt_origin TEXT NOT NULL CHECK (receipt_origin='synthetic_fixture'),
            employer_reference TEXT NOT NULL,
            attempt_started_at TEXT NOT NULL,
            received_at TEXT NOT NULL,
            portal_http_status INTEGER NOT NULL CHECK (portal_http_status BETWEEN 200 AND 299),
            outgoing_post_count INTEGER NOT NULL CHECK (outgoing_post_count=1),
            receipt_marker TEXT NOT NULL,
            receipt_text_sha256 TEXT NOT NULL,
            evidence_sha256 TEXT NOT NULL,
            payload_sha256 TEXT NOT NULL,
            PRIMARY KEY (claim_id),
            UNIQUE (case_key, application_url),
            FOREIGN KEY (claim_id, case_key, application_url)
              REFERENCES reservations (claim_id, case_key, application_url)
        );
        CREATE TABLE receipt_audit (
            audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            fixture_id TEXT NOT NULL,
            fixture_sha256 TEXT NOT NULL,
            claim_id TEXT NOT NULL,
            case_key TEXT NOT NULL,
            application_url TEXT NOT NULL,
            event TEXT NOT NULL CHECK (event='official_receipt_recorded'),
            payload_sha256 TEXT NOT NULL,
            evidence_sha256 TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            UNIQUE (claim_id, event, payload_sha256),
            FOREIGN KEY (claim_id, case_key, application_url)
              REFERENCES reservations (claim_id, case_key, application_url)
        );
        CREATE TRIGGER official_receipts_no_update
        BEFORE UPDATE ON official_receipts
        BEGIN SELECT RAISE(ABORT, 'official_receipts_are_immutable'); END;
        CREATE TRIGGER official_receipts_no_delete
        BEFORE DELETE ON official_receipts
        BEGIN SELECT RAISE(ABORT, 'official_receipts_are_immutable'); END;
        CREATE TRIGGER receipt_audit_no_update
        BEFORE UPDATE ON receipt_audit
        BEGIN SELECT RAISE(ABORT, 'receipt_audit_is_append_only'); END;
        CREATE TRIGGER receipt_audit_no_delete
        BEFORE DELETE ON receipt_audit
        BEGIN SELECT RAISE(ABORT, 'receipt_audit_is_append_only'); END;
        """)

    def _assert_fixture_identity(self, fixture_id, fixture_sha256, claim_id,
                                  case_key, application_url, role_label):
        try:
            normalized = str(UUID(str(claim_id)))
        except (ValueError, TypeError, AttributeError):
            raise ReservationMismatch("claim_uuid_invalid") from None
        if (fixture_id != self.SPEECH_FIXTURE_ID
                or fixture_sha256 != self.SPEECH_FIXTURE_SHA256
                or normalized != claim_id or normalized != self.SPEECH_CLAIM
                or case_key != self.SPEECH_CASE
                or application_url != self.SPEECH_URL
                or role_label != self.SPEECH_ROLE):
            raise ReservationMismatch("only_exact_synthetic_speech_fixture_allowed")

    def reserve(self, *, fixture_id, fixture_sha256, claim_id, case_key,
                application_url, role_label, claimed_at):
        """Create or re-read the one exact reservation; never overwrite it."""
        self._assert_fixture_identity(fixture_id, fixture_sha256, claim_id,
                                      case_key, application_url, role_label)
        _utc(claimed_at, "claimed_at")
        self._db.execute("BEGIN IMMEDIATE")
        try:
            existing = _row(self._db.execute(
                "SELECT * FROM reservations WHERE claim_id=? AND case_key=? AND application_url=?",
                (claim_id, case_key, application_url)))
            if existing is None:
                conflict = self._db.execute(
                    "SELECT 1 FROM reservations WHERE claim_id=? OR case_key=? OR application_url=?",
                    (claim_id, case_key, application_url)).fetchone()
                if conflict:
                    raise ReservationMismatch("reservation_identity_conflict")
                self._db.execute(
                    "INSERT INTO reservations VALUES (?,?,?,?,?,?,?,'reserved')",
                    (fixture_id, fixture_sha256, claim_id, case_key, application_url,
                     role_label, claimed_at))
            elif (existing["fixture_id"], existing["fixture_sha256"],
                  existing["role_label"], existing["claimed_at"]) != (
                      fixture_id, fixture_sha256, role_label, claimed_at):
                raise ReservationMismatch("reservation_replay_mismatch")
            result = _row(self._db.execute(
                "SELECT * FROM reservations WHERE claim_id=? AND case_key=? AND application_url=?",
                (claim_id, case_key, application_url)))
            self._db.execute("COMMIT")
            return result
        except Exception:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def _validate_evidence(self, evidence, reservation):
        required = {
            "fixture_id", "fixture_sha256", "claim_id", "case_key",
            "application_url", "role_label", "receipt_origin",
            "attempt_started_at", "received_at", "portal_http_status", "outgoing_post_count",
            "receipt_marker", "receipt_text", "employer_reference", "receipt_text_sha256",
            "evidence_signature",
        }
        if not isinstance(evidence, dict) or set(evidence) != required:
            raise EvidenceRejected("evidence_schema_mismatch")
        unsigned = {key: value for key, value in evidence.items() if key != "evidence_signature"}
        if self._verify(unsigned, evidence.get("evidence_signature")) is not True:
            raise EvidenceRejected("evidence_signature_invalid")
        for key in ("fixture_id", "fixture_sha256", "claim_id", "case_key",
                    "application_url", "role_label"):
            if evidence.get(key) != reservation.get(key):
                raise EvidenceRejected("evidence_reservation_mismatch_" + key)
        if evidence.get("receipt_origin") != self.ORIGIN:
            raise EvidenceRejected("receipt_origin_invalid")
        if type(evidence.get("portal_http_status")) is not int or not 200 <= evidence["portal_http_status"] < 300:
            raise EvidenceRejected("portal_http_status_invalid")
        if type(evidence.get("outgoing_post_count")) is not int or evidence["outgoing_post_count"] != 1:
            raise EvidenceRejected("exactly_one_synthetic_post_required")
        if evidence.get("receipt_marker") != self.RECEIPT_MARKER:
            raise EvidenceRejected("receipt_marker_invalid")
        receipt_text = evidence.get("receipt_text")
        if not isinstance(receipt_text, str):
            raise EvidenceRejected("receipt_text_missing")
        normalized = "\n".join(line.strip() for line in receipt_text.splitlines() if line.strip())
        if self.CONFIRMATION not in normalized or self.RECEIPT_MARKER not in normalized:
            raise EvidenceRejected("exact_speech_confirmation_missing")
        refs = re.findall(
            r"(?im)^Application ID:\s*([A-Za-z0-9][A-Za-z0-9._/-]{3,79})\s*$", normalized)
        supplied = evidence.get("employer_reference")
        if len(refs) != 1 or not isinstance(supplied, str) or refs[0] != supplied:
            raise EvidenceRejected("employer_reference_contradictory_or_missing")
        text_digest = _sha256(normalized.encode("utf-8"))
        if evidence.get("receipt_text_sha256") != text_digest:
            raise EvidenceRejected("receipt_text_digest_mismatch")
        claimed = _utc(reservation["claimed_at"], "claimed_at")
        attempted = _utc(evidence.get("attempt_started_at"), "attempt_started_at")
        received = _utc(evidence.get("received_at"), "received_at")
        if attempted < claimed:
            raise EvidenceRejected("attempt_predates_reservation")
        if received <= attempted:
            raise EvidenceRejected("receipt_not_after_attempt")
        return unsigned, text_digest, _sha256(_canonical(unsigned))

    def _after_receipt_insert(self):
        """Fault-injection seam used only by the isolated test subclass."""
        return None

    def record_receipt(self, evidence):
        """Lock exact UUID+case+URL, write receipt/audit/state in one transaction."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            claim_id = evidence.get("claim_id") if isinstance(evidence, dict) else None
            case_key = evidence.get("case_key") if isinstance(evidence, dict) else None
            application_url = evidence.get("application_url") if isinstance(evidence, dict) else None
            reservation = _row(self._db.execute(
                "SELECT * FROM reservations WHERE claim_id=? AND case_key=? AND application_url=?",
                (claim_id, case_key, application_url)))
            if reservation is None:
                raise ReservationMismatch("exact_reserved_claim_case_url_not_found")
            unsigned, text_digest, payload_sha = self._validate_evidence(evidence, reservation)
            evidence_sha = _sha256(_canonical(evidence))
            existing = _row(self._db.execute(
                "SELECT * FROM official_receipts WHERE claim_id=? AND case_key=? AND application_url=?",
                (claim_id, case_key, application_url)))
            if existing is not None:
                audit = _row(self._db.execute(
                    "SELECT * FROM receipt_audit WHERE claim_id=? AND case_key=? AND application_url=?",
                    (claim_id, case_key, application_url)))
                if (existing["payload_sha256"] != payload_sha
                        or existing["evidence_sha256"] != evidence_sha
                        or audit is None or audit["payload_sha256"] != payload_sha
                        or audit["evidence_sha256"] != evidence_sha
                        or reservation["state"] != "receipt_verified"):
                    raise ReceiptConflict("existing_receipt_differs_or_audit_incomplete")
                self._assert_readback(existing, audit, reservation, unsigned,
                                      text_digest, evidence_sha, payload_sha)
                self._db.execute("COMMIT")
                return ReceiptReadback(reservation, existing, audit, True)
            if reservation["state"] != "reserved":
                raise ReceiptConflict("reservation_not_in_reserved_state")

            self._db.execute(
                """INSERT INTO official_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (unsigned["fixture_id"], unsigned["fixture_sha256"],
                 claim_id, case_key, application_url, reservation["role_label"], self.ORIGIN,
                 unsigned["employer_reference"], unsigned["attempt_started_at"], unsigned["received_at"],
                 unsigned["portal_http_status"], unsigned["outgoing_post_count"],
                 unsigned["receipt_marker"], text_digest, evidence_sha, payload_sha))
            self._after_receipt_insert()
            recorded_at = datetime.now(timezone.utc).isoformat()
            self._db.execute(
                """INSERT INTO receipt_audit
                   (fixture_id,fixture_sha256,claim_id,case_key,application_url,event,
                    payload_sha256,evidence_sha256,recorded_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (unsigned["fixture_id"], unsigned["fixture_sha256"], claim_id, case_key,
                 application_url, "official_receipt_recorded", payload_sha,
                 evidence_sha, recorded_at))
            updated = self._db.execute(
                """UPDATE reservations SET state='receipt_verified'
                   WHERE claim_id=? AND case_key=? AND application_url=? AND state='reserved'""",
                (claim_id, case_key, application_url)).rowcount
            if updated != 1:
                raise ReceiptConflict("reservation_state_transition_not_unique")
            read_reservation = _row(self._db.execute(
                "SELECT * FROM reservations WHERE claim_id=? AND case_key=? AND application_url=?",
                (claim_id, case_key, application_url)))
            read_receipt = _row(self._db.execute(
                "SELECT * FROM official_receipts WHERE claim_id=? AND case_key=? AND application_url=?",
                (claim_id, case_key, application_url)))
            read_audit = _row(self._db.execute(
                "SELECT * FROM receipt_audit WHERE claim_id=? AND case_key=? AND application_url=?",
                (claim_id, case_key, application_url)))
            if read_reservation is None or read_receipt is None or read_audit is None:
                raise ReceiptConflict("transactional_readback_missing")
            self._assert_readback(read_receipt, read_audit, read_reservation,
                                  unsigned, text_digest, evidence_sha, payload_sha)
            self._db.execute("COMMIT")
            return ReceiptReadback(read_reservation, read_receipt, read_audit, False)
        except Exception:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def _assert_readback(self, receipt, audit, reservation, unsigned,
                         text_digest, evidence_sha, payload_sha):
        exact = {
            "fixture_id": unsigned["fixture_id"],
            "fixture_sha256": unsigned["fixture_sha256"],
            "claim_id": unsigned["claim_id"], "case_key": unsigned["case_key"],
            "application_url": unsigned["application_url"], "role_label": unsigned["role_label"],
            "receipt_origin": unsigned["receipt_origin"],
            "employer_reference": unsigned["employer_reference"],
            "attempt_started_at": unsigned["attempt_started_at"],
            "received_at": unsigned["received_at"],
            "portal_http_status": unsigned["portal_http_status"],
            "outgoing_post_count": unsigned["outgoing_post_count"],
            "receipt_marker": unsigned["receipt_marker"],
            "receipt_text_sha256": text_digest, "evidence_sha256": evidence_sha,
            "payload_sha256": payload_sha,
        }
        if any(receipt.get(key) != value for key, value in exact.items()):
            raise ReceiptConflict("receipt_readback_mismatch")
        if (audit.get("fixture_id") != unsigned["fixture_id"]
                or audit.get("fixture_sha256") != unsigned["fixture_sha256"]
                or audit.get("claim_id") != unsigned["claim_id"]
                or audit.get("case_key") != unsigned["case_key"]
                or audit.get("application_url") != unsigned["application_url"]
                or audit.get("event") != "official_receipt_recorded"
                or audit.get("payload_sha256") != payload_sha
                or audit.get("evidence_sha256") != receipt.get("evidence_sha256")
                or reservation.get("fixture_id") != unsigned["fixture_id"]
                or reservation.get("fixture_sha256") != unsigned["fixture_sha256"]
                or reservation.get("claim_id") != unsigned["claim_id"]
                or reservation.get("case_key") != unsigned["case_key"]
                or reservation.get("application_url") != unsigned["application_url"]
                or reservation.get("state") != "receipt_verified"):
            raise ReceiptConflict("audit_or_reservation_readback_mismatch")
        recorded_at = _utc(audit.get("recorded_at"), "audit_recorded_at")
        received_at = _utc(unsigned["received_at"], "received_at")
        if recorded_at < received_at:
            raise ReceiptConflict("audit_recorded_before_receipt")

    def counts(self):
        return {
            "reservations": self._db.execute("SELECT count(*) FROM reservations").fetchone()[0],
            "receipts": self._db.execute("SELECT count(*) FROM official_receipts").fetchone()[0],
            "audits": self._db.execute("SELECT count(*) FROM receipt_audit").fetchone()[0],
            "receipt_verified_reservations": self._db.execute(
                "SELECT count(*) FROM reservations WHERE state='receipt_verified'").fetchone()[0],
        }
