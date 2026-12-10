"""CLI entry for the development benchmark runner."""
from __future__ import annotations

import argparse

from benchmark_runner import BenchmarkRunner


def main() -> None:
    parser = argparse.ArgumentParser(description="Run controlled 2D-to-3D benchmarks")
    parser.add_argument("manifest", help="JSON manifest containing image/reference/object_id records")
    parser.add_argument("--output-dir", default="benchmark-results")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    report = BenchmarkRunner(args.output_dir).run(
        args.manifest,
        repeats=args.repeats,
        seed=args.seed,
    )
    print(f"Wrote {args.output_dir}/benchmark-report.json")
    print(f"Records: {report['record_count']}; failures: {report['failure_count']}")


if __name__ == "__main__":
    main()
