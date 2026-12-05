"""Command-line entry point: `handoff probe [--json] [--keep]`."""

from __future__ import annotations

import argparse
import sys


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="handoff",
        description="Find out what on this machine will execute what your AI coding agent writes.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    probe = sub.add_parser("probe", help="plant inert canaries, trigger them, report which fired")
    probe.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    probe.add_argument(
        "--keep", action="store_true",
        help="keep temp repos and fired markers for inspection (you clean up)",
    )

    args = parser.parse_args(argv)

    # Windows consoles may not be UTF-8; never crash on the report's punctuation.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    if args.command == "probe":
        from handoff import probe as probe_mod, report

        results = probe_mod.run_probe(keep=args.keep)
        print(report.to_json(results) if args.json else report.to_text(results))
        # Exit 1 only if a surface could not be tested; firing is a finding, not a failure.
        return 1 if any(r.status == "error" for r in results) else 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
