"""Invoke the existing work01 data-report motor on one reviewed synthetic fixture."""
import json
import sys
from data_report import build_report

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(2)
    print(json.dumps(build_report(sys.argv[1], sys.argv[2]), separators=(",", ":")))
