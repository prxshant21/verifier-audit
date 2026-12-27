from __future__ import annotations

import argparse

from .audit import audit_task


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="verifier-audit", description=__doc__)
    parser.add_argument("tasks", nargs="+", help="task directories to audit")
    parser.add_argument("--threshold", type=float, default=0.9, help="minimum kill rate (default 0.9)")
    parser.add_argument("--runs", type=int, default=3, help="times to repeat the reference run")
    args = parser.parse_args(argv)

    failed = False
    for path in args.tasks:
        r = audit_task(path, runs=args.runs)
        ok = r.ok(args.threshold)
        failed |= not ok
        print(f"{'PASS' if ok else 'FAIL'}  {r.task}")
        print(f"      start state rejected   {'yes' if r.start_rejected else 'NO'}")
        print(f"      reference accepted     {r.reference_passes}/{r.reference_runs} runs")
        print(f"      mutants killed         {r.killed}/{r.total} ({r.kill_rate:.0%})")
        if r.accepted:
            print(f"      accepted equivalents   {r.accepted}")
        for name, m in r.survivors:
            print(f"      survived: {name}:{m.line}  {m.description}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
