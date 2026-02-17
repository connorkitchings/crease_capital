#!/usr/bin/env python3
"""CLI script for running data quality checks.

Usage:
    python scripts/quality_check.py
    python scripts/quality_check.py --output json
    python scripts/quality_check.py --max-age 30 --min-coverage 90
    python scripts/quality_check.py --report artifacts/quality_report.json

Exit Codes:
    0 - All checks passed
    1 - Some checks failed
    2 - Warnings only (with --fail-on-warning)
"""

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.ingestion.quality_checks import DataQualityChecker, QualityReport


def format_status(status: str) -> str:
    """Format status with color indicators."""
    colors = {
        "pass": "\033[92m✓ PASS\033[0m",
        "warning": "\033[93m⚠ WARNING\033[0m",
        "fail": "\033[91m✗ FAIL\033[0m",
    }
    return colors.get(status, status)


def print_text_report(report: QualityReport) -> None:
    """Print human-readable quality report."""
    print("=" * 70)
    print(f"Data Quality Report - {report.run_at.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print("=" * 70)
    print()

    # Summary
    print("Summary:")
    print(f"  Total checks: {report.summary['total']}")
    print(f"  Passed: {report.summary['pass']}")
    print(f"  Warnings: {report.summary['warning']}")
    print(f"  Failed: {report.summary['fail']}")
    print()

    # Individual checks
    print("Checks:")
    for check in report.checks:
        status = format_status(check.status.value)
        print(f"  [{status}] {check.check_name}")
        print(f"           {check.message}")

        # Print key details
        if check.details:
            details_str = []
            for key, value in check.details.items():
                if isinstance(value, (int, float)):
                    details_str.append(f"{key}={value}")
                elif isinstance(value, str) and len(value) < 50:
                    details_str.append(f"{key}={value}")
            if details_str:
                print(f"           ({', '.join(details_str)})")
        print()

    print("=" * 70)


def write_json_report(report: QualityReport, path: Optional[str]) -> None:
    """Write report to JSON file."""
    if not path:
        return

    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w") as f:
        json.dump(report.to_dict(), f, indent=2)

    print(f"\nReport written to: {output_path}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run data quality checks for the betting analytics pipeline"
    )
    parser.add_argument(
        "--output",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument(
        "--report",
        type=str,
        help="Write JSON report to this file path",
    )
    parser.add_argument(
        "--max-age",
        type=int,
        default=60,
        help="Maximum acceptable data age in minutes (default: 60)",
    )
    parser.add_argument(
        "--min-coverage",
        type=float,
        default=80.0,
        help="Minimum required coverage percentage (default: 80)",
    )
    parser.add_argument(
        "--anomaly-threshold",
        type=int,
        default=50,
        help="Line movement threshold for anomaly detection (default: 50)",
    )
    parser.add_argument(
        "--fail-on-warning",
        action="store_true",
        help="Exit with error code if any warnings exist",
    )
    args = parser.parse_args()

    print("Running data quality checks...")
    print(f"  Max age: {args.max_age} minutes")
    print(f"  Min coverage: {args.min_coverage}%")
    print(f"  Anomaly threshold: {args.anomaly_threshold} points")
    print()

    # Run checks
    checker = DataQualityChecker(
        max_age_minutes=args.max_age,
        min_coverage_pct=args.min_coverage,
        anomaly_threshold=Decimal(str(args.anomaly_threshold)),
    )

    try:
        report = checker.run_all_checks()
    except Exception as e:
        print(f"ERROR: Failed to run quality checks: {e}")
        return 1

    # Output report
    if args.output == "json":
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print_text_report(report)

    # Write report file if requested
    if args.report:
        write_json_report(report, args.report)

    # Determine exit code
    if report.has_failures:
        return 1
    elif args.fail_on_warning and report.has_warnings:
        return 2
    else:
        return 0


if __name__ == "__main__":
    sys.exit(main())
