"""One-message, read-only Gmail OAuth verifier for the existing YPAI Motion receipt.

This is a LOCAL desktop utility. It is not imported by or deployed with the
Render executor. It uses a separate user-approved OAuth Desktop client and
only the gmail.readonly scope. It fetches one exact Gmail message ID; it does
not search the mailbox, send mail, alter labels, open links, or touch a portal.

OAuth credentials and refresh tokens must stay outside the repository.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from rev240_motion_existing_email_receipt import (
    EmailReceiptBlocked,
    GmailConnectorIdentityAdapter,
    GoogleGmailApiServiceReader,
)

SCOPES = ("https://www.googleapis.com/auth/gmail.readonly",)
EXPECTED_MESSAGE_ID = "1a219cfb4543ffeb"
EXPECTED_RECEIVED_AT = "2026-11-26T21:42:51+00:00"
DEFAULT_TOKEN_PATH = (
    Path.home() / ".config" / "sjm-control360" / "gmail-readonly-token.json"
)


def _ensure_outside_repository(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    repository_root = Path(__file__).resolve().parents[2]
    try:
        resolved.relative_to(repository_root)
    except ValueError:
        return resolved
    raise ValueError("oauth_files_must_be_outside_repository")


def _save_token_private(token_path: Path, token_json: str) -> None:
    token_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        os.chmod(token_path.parent, 0o700)
    except OSError:
        raise RuntimeError("token_directory_permissions_unavailable") from None

    fd, temporary_name = tempfile.mkstemp(
        prefix=".gmail-token-", suffix=".tmp", dir=str(token_path.parent)
    )
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(token_json)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, token_path)
        os.chmod(token_path, 0o600)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)


def load_authorized_gmail_service(
    credentials_path: Path,
    token_path: Path = DEFAULT_TOKEN_PATH,
) -> Any:
    """Run explicit desktop OAuth consent or refresh a local readonly token."""
    credentials_path = _ensure_outside_repository(credentials_path)
    token_path = _ensure_outside_repository(token_path)
    if not credentials_path.is_file():
        raise FileNotFoundError("oauth_desktop_credentials_json_missing")

    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError:
        raise RuntimeError("gmail_oauth_dependencies_not_installed") from None

    credentials = None
    if token_path.is_file():
        try:
            os.chmod(token_path, 0o600)
            credentials = Credentials.from_authorized_user_file(
                str(token_path), list(SCOPES)
            )
        except Exception:
            raise RuntimeError("saved_gmail_token_invalid") from None

    if not credentials or not credentials.valid or not credentials.has_scopes(SCOPES):
        if credentials and credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(Request())
            except Exception:
                raise RuntimeError("gmail_token_refresh_failed_reauthorize") from None
        else:
            try:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(credentials_path), list(SCOPES)
                )
                credentials = flow.run_local_server(
                    port=0,
                    open_browser=True,
                    access_type="offline",
                    prompt="consent",
                )
            except Exception:
                raise RuntimeError("gmail_oauth_consent_failed") from None
        _save_token_private(token_path, credentials.to_json())

    try:
        return build(
            "gmail", "v1", credentials=credentials, cache_discovery=False
        )
    except Exception:
        raise RuntimeError("gmail_api_service_build_failed") from None


def verify_motion_receipt_service(
    service: Any,
    *,
    message_id: str = EXPECTED_MESSAGE_ID,
    expected_received_at: str = EXPECTED_RECEIVED_AT,
    dnsfunc: Callable[..., bytes] | None = None,
) -> dict[str, Any]:
    """Verify the exact receipt and return a sanitized result only."""
    try:
        expected_time = datetime.fromisoformat(
            expected_received_at.replace("Z", "+00:00")
        )
    except (TypeError, ValueError):
        raise EmailReceiptBlocked("expected_received_at_invalid") from None
    if expected_time.tzinfo is None or expected_time.utcoffset() is None:
        raise EmailReceiptBlocked("expected_received_at_timezone_required")

    reader = GoogleGmailApiServiceReader(service)
    adapter = GmailConnectorIdentityAdapter(
        reader.read_message,
        reader.read_profile,
        dnsfunc=dnsfunc,
    )
    identity = adapter.authenticate(message_id, expected_time)

    return {
        "status": "live_gmail_receipt_cryptographically_verified",
        "provider": "google_gmail_api",
        "gmail_message_id": identity.message_id,
        "gmail_thread_id": identity.thread_id,
        "sender": identity.from_address,
        "recipient_mailbox_bound": True,
        "received_at": identity.received_at.isoformat(),
        "employer_reference_present": bool(identity.employer_reference),
        "employer_reference_sha256": hashlib.sha256(
            identity.employer_reference.encode("utf-8")
        ).hexdigest(),
        "dkim_verified": True,
        "dkim_domain": identity.dkim_domain,
        "dkim_selector": identity.dkim_selector,
        "google_auth_results_corroborated": True,
        "body_sha256": identity.body_sha256,
        "raw_mime_sha256": identity.raw_sha256,
        "raw_mime_returned": False,
        "body_returned": False,
        "one_time_signin_material_returned": False,
        "mailbox_search_performed": False,
        "mail_sent": False,
        "labels_changed": False,
        "portal_calls": 0,
        "database_writes": 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify one existing YPAI Motion Gmail receipt; read-only."
    )
    parser.add_argument(
        "--credentials",
        required=True,
        help="Path to the downloaded Google OAuth Desktop client JSON (outside this repo).",
    )
    parser.add_argument(
        "--token-file",
        default=str(DEFAULT_TOKEN_PATH),
        help="Private local token path outside this repo.",
    )
    parser.add_argument(
        "--message-id",
        default=EXPECTED_MESSAGE_ID,
        help="Exact Gmail message ID; defaults to the existing receipt.",
    )
    parser.add_argument(
        "--received-at",
        default=EXPECTED_RECEIVED_AT,
        help="Expected UTC receipt timestamp from the existing record.",
    )
    args = parser.parse_args()

    try:
        service = load_authorized_gmail_service(
            Path(args.credentials), Path(args.token_file)
        )
        result = verify_motion_receipt_service(
            service,
            message_id=args.message_id,
            expected_received_at=args.received_at,
        )
    except EmailReceiptBlocked as exc:
        result = {
            "status": "blocked",
            "reason": str(exc),
            "mail_sent": False,
            "portal_calls": 0,
            "database_writes": 0,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    except Exception as exc:
        result = {
            "status": "blocked",
            "reason": type(exc).__name__,
            "mail_sent": False,
            "portal_calls": 0,
            "database_writes": 0,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
