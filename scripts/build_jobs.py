"""CLI: build docs/jobs_v1.json from the data.go.kr job API. Key comes from DATA_GO_KR_API_KEY."""
import argparse
import json
import os
import pathlib
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sjob import build  # noqa: E402
from sjob.api import ApiClient, ApiError, redact  # noqa: E402

KST = ZoneInfo("Asia/Seoul")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--today", help="YYYY-MM-DD override (Asia/Seoul date)")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--out", default=str(ROOT / "docs" / "jobs_v1.json"))
    parser.add_argument("--cache", default=str(ROOT / "cache" / "details_v1.json"))
    args = parser.parse_args(argv)

    key = os.environ.get("DATA_GO_KR_API_KEY", "")
    if not key:
        print("error: DATA_GO_KR_API_KEY is not set", file=sys.stderr)
        return 1
    now = datetime.now(KST).replace(microsecond=0)
    today = date.fromisoformat(args.today) if args.today else now.date()
    paths = build.Paths(pathlib.Path(args.out), pathlib.Path(args.cache),
                        ROOT / "data" / "regions_v1.json", ROOT / "data" / "employment_types.json")
    try:
        log = (lambda message: print(message, file=sys.stderr)) if args.verbose else None
        stats = build.run(ApiClient(key), paths, today, now, log=log)
    except (ApiError, build.GuardError, ValueError) as exc:
        print(redact(f"error: {exc}", key), file=sys.stderr)
        return 1
    verb = "wrote" if stats["wrote"] else "cache unchanged"
    target = f" {pathlib.Path(args.out).name}" if stats["wrote"] else ""
    print(f"{verb}{target} stats={json.dumps(stats, ensure_ascii=False, sort_keys=True)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
