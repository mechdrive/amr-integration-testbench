import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

from .engine import BUGS, FAULTS, simulate, validate, check
from .report import result, write
from .wire import listener, serve, loopback

DEFAULT = Path(__file__).resolve().parent.parent/"scenarios"/"suite.json"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def main():
    cli = argparse.ArgumentParser(description="Check simulated AMR pickup behaviour.")
    actions = cli.add_subparsers(dest="action", required=True)
    for name in ("run", "serve", "benchmark"):
        parser = actions.add_parser(name)
        parser.add_argument("--suite", default=DEFAULT)
        parser.add_argument("--case", choices=sorted(FAULTS), required=name == "serve")
        if name != "serve":
            parser.add_argument("--tcp", action="store_true")
        if name == "run":
            parser.add_argument("--bug", default="none", choices=sorted(BUGS))
        if name != "benchmark":
            parser.add_argument("--out")
        else:
            parser.add_argument("--runs", type=int, default=100)
    for name in ("replay", "check"):
        actions.add_parser(name).add_argument("trace")
    args = cli.parse_args()
    if args.action in ("replay", "check"):
        data = load(args.trace)
        if (not isinstance(data, dict) or data["schema"] != 1 or not data["results"]
                or data["mode"] not in ("memory", "loopback", "external") or data["bug"] not in BUGS):
            raise ValueError("Expected nonempty schema 1 trace")
        failed = 0
        for item in data["results"]:
            case, rows = item["case"], item["rows"]
            errors = check(case, rows)
            if args.action == "replay":
                if data["mode"] == "external":
                    raise ValueError("Use check for external observations")
                if simulate(case, data["bug"]) != rows or errors != item["failures"]:
                    raise ValueError("Replay diverged: "+case["name"])
            if errors:
                print(case["name"], errors[0])
                failed += 1
        print(args.action, len(data["results"]), "scenarios,", failed, "policy failures")
        return int(bool(failed))
    cases = load(args.suite)
    if not isinstance(cases, list):
        raise ValueError("Suite must be an array")
    for case in cases:
        validate(case)
    cases = [c for c in cases if not args.case or args.case == c["fault"]]
    if not cases or (args.action == "serve" and len(cases) != 1):
        raise ValueError("Check scenario selection")
    tcp = getattr(args, "tcp", False)
    run = loopback if tcp else simulate
    if args.action == "benchmark":
        if args.runs <= 0:
            raise ValueError("Use a positive run count")
        reference = [simulate(c) for c in cases]
        if any(check(c, r) for c, r in zip(cases, reference)):
            raise ValueError("Reference policy failed")
        durations = []
        for _ in range(args.runs):
            start = time.perf_counter()
            if [run(c) for c in cases] != reference:
                raise ValueError("Mismatch against in-memory baseline")
            durations.append((time.perf_counter()-start)*1000)
        print(f"{len(cases)*args.runs} traces matched; median suite {statistics.median(durations):.2f} ms; "
              f"{1000*len(cases)*args.runs/sum(durations):.1f} scenarios/s")
        return 0
    folder = Path(args.out or datetime.now().strftime("runs/%Y%m%d-%H%M%S-%f"))
    if folder.exists():
        raise ValueError("Choose a new output directory")
    bug = getattr(args, "bug", "none")
    if args.action == "serve":
        with listener(15020) as server:
            print("Waiting on 127.0.0.1:15020 for one controller", flush=True)
            results = [result(cases[0], serve(server, cases[0]))]
        mode = "external"
    else:
        results = [result(c, run(c, bug)) for c in cases]
        mode = "loopback" if tcp else "memory"
    failed = write(folder, results, mode, bug)
    for item in results:
        if item["failures"]:
            print(item["case"]["name"], item["failures"][0])
    print(len(results)-failed, "passed,", failed, "failed;", folder/"report.html")
    return int(bool(failed))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError) as error:
        print("Input or transport error:", error, file=sys.stderr)
        sys.exit(2)
