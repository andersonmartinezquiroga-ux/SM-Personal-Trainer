"""Check a collected GET /healthz response; never contacts the service."""
import argparse
import json
import re
import sys

EXPECTED = {
    "service": "sjm-playwright-executor",
    "status": "ready",
    "version": "autonomy-prepare-workflow-v1",
    "external_submission": "disabled_without_exact_case_approval",
    "supabase": "queue_driven_external",
}

def validate(response, http_status, release, max_approved_cases):
    if http_status != 200:
        return "unexpected_http_status"
    if not isinstance(response, dict):
        return "invalid_response"
    for key, expected in EXPECTED.items():
        if response.get(key) != expected:
            return f"unexpected_{key}"
    if not isinstance(release, str) or not re.fullmatch(r"[a-f0-9]{40}", release):
        return "invalid_expected_release"
    if response.get("release_commit") != release:
        return "unexpected_release_commit"
    count = response.get("approved_case_count")
    if (type(count) is not int or type(max_approved_cases) is not int
            or not 0 <= count <= max_approved_cases):
        return "approved_case_count_out_of_bounds"
    return None

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http-status", type=int, required=True)
    parser.add_argument("--release", required=True)
    parser.add_argument("--max-approved-cases", type=int, default=2)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError
        payload = json.loads(raw)
    except (ValueError, RecursionError):
        print("health_unverified:invalid_json", file=sys.stderr)
        return 1
    problem = validate(payload, args.http_status, args.release, args.max_approved_cases)
    if problem:
        print(f"health_unverified:{problem}", file=sys.stderr)
        return 1
    print("health_contract_verified:readiness_only")
    return 0

if __name__ == "__main__":
    sys.exit(main())
