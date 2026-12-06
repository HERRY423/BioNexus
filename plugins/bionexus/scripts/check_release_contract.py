"""Validate the frozen support scope or its separate maintainer activation record."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from bionexus.release_contract import check_release
from bionexus.versions import VERSION


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default=VERSION)
    parser.add_argument("--scope-only", action="store_true", help="Check the support surface without asserting an activated SLA")
    args = parser.parse_args()
    result = check_release(ROOT, args.version, require_activation=not args.scope_only)
    print(json.dumps(result, indent=2))
    return int(result["status"] == "BLOCKED")


if __name__ == "__main__":
    raise SystemExit(main())
