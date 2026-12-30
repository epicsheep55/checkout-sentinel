"""Run the reference matrix. Recheck actual pytest evidence and emit a single HTML file."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from sentinel.gate import EXPECTED
from sentinel.report import assemble

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=["matrix", *EXPECTED],
        default="matrix",
        help="Default: the clean baseline followed by all three seeded faults.",
    )
    parser.add_argument("--rebuild", action="store_true", help="Only render existing run evidence.")
    args = parser.parse_args()
    modes = list(EXPECTED) if args.mode == "matrix" else [args.mode]
    process_errors = []
    if not args.rebuild:
        for mode in modes:
            print(f"\n>> Checkout Sentinel / {mode}", flush=True)
            if EXPECTED[mode]:
                print(
                    "Expected failed assertions for " + ", ".join(sorted(EXPECTED[mode])),
                    flush=True,
                )
            directory = ARTIFACTS / mode
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "run.json").unlink(missing_ok=True)
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "-m",
                    "not report",
                    "--record",
                    "--fault",
                    mode,
                    "--tb=short",
                ],
                cwd=ROOT,
                check=False,
            )
            wanted = 1 if EXPECTED[mode] else 0
            if result.returncode != wanted:
                process_errors.append(
                    f"{mode}: process returned {result.returncode}, expected {wanted}"
                )
    try:
        output, errors = assemble(ARTIFACTS, modes)
    except (OSError, KeyError, ValueError) as exc:
        print(f"Cannot assemble trustworthy evidence: {exc}", file=sys.stderr)
        return 2
    print(f"\nReport: {output}")
    if errors or process_errors:
        print("Evidence gate failed", *process_errors, *errors, sep="\n  ", file=sys.stderr)
        return 1
    faults = sum(bool(EXPECTED[mode]) for mode in modes)
    print(f"Gate passed | {len(modes)} run(s) checked | {faults} seeded fault(s) detected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
