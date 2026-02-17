#!/usr/bin/env python3
"""CLI script to view and compare pilot ingestion runs.

Usage:
    python scripts/view_pilot_runs.py artifacts/pilot_runs/
    python scripts/view_pilot_runs.py artifacts/pilot_runs/ --compare
    python scripts/view_pilot_runs.py artifacts/pilot_runs/ --latest
    python scripts/view_pilot_runs.py artifacts/pilot_runs/run_20260216_143022.json

This script helps analyze pilot runs over time to identify when Covers
consensus data becomes available and track ingestion reliability.
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_run_file(path: Path) -> Optional[Dict[str, Any]]:
    """Load a single pilot run JSON file."""
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError) as e:
        print(f"Warning: Could not load {path}: {e}")
        return None


def load_all_runs(directory: Path) -> List[Dict[str, Any]]:
    """Load all pilot run JSON files from a directory."""
    runs = []

    if not directory.exists():
        print(f"Directory not found: {directory}")
        return runs

    for file_path in sorted(directory.glob("*.json")):
        run = load_run_file(file_path)
        if run:
            run["_file"] = file_path.name
            runs.append(run)

    return runs


def format_timestamp(iso_str: str) -> str:
    """Format ISO timestamp for display."""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso_str


def print_summary(runs: List[Dict[str, Any]]) -> None:
    """Print summary table of all runs."""
    if not runs:
        print("No pilot runs found.")
        return

    print("=" * 100)
    print(f"Pilot Run Summary ({len(runs)} runs)")
    print("=" * 100)
    print()

    # Header
    print(
        f"{'Time':<18} {'Status':<12} {'Source':<18} {'Parsed':<8} "
        f"{'Matched':<8} {'Match%':<8} {'Consensus':<10} {'No-Cons':<10}"
    )
    print("-" * 100)

    for run in runs:
        started = format_timestamp(run.get("run_started_at", "N/A"))
        status = run.get("status", "unknown")
        diag = run.get("diagnostics", {})

        source = diag.get("source", "N/A")[:17]
        parsed = run.get("parsed_games", 0)
        matched = run.get("matched_games", 0)
        match_rate = run.get("match_rate_pct", 0)
        consensus = diag.get("consensus_splits_parsed", 0)
        no_consensus = diag.get("no_consensus_pages", 0)

        # Status color coding
        status_display = status
        if status == "ok" or status == "ok_dry_run":
            status_display = f"\033[92m{status}\033[0m"
        elif status in ["no_splits", "low_match_rate"]:
            status_display = f"\033[93m{status}\033[0m"
        elif "fail" in status or status in ["no_rows_updated", "invalid_percentages"]:
            status_display = f"\033[91m{status}\033[0m"

        print(
            f"{started:<18} {status_display:<22} {source:<18} {parsed:<8} "
            f"{matched:<8} {match_rate:<8.1f} {consensus:<10} {no_consensus:<10}"
        )

    print("=" * 100)
    print()


def print_latest(runs: List[Dict[str, Any]]) -> None:
    """Print detailed view of the latest run."""
    if not runs:
        print("No pilot runs found.")
        return

    latest = runs[-1]
    print_run_details(latest)


def print_run_details(run: Dict[str, Any]) -> None:
    """Print detailed information about a single run."""
    print("=" * 70)
    print("Pilot Run Details")
    print("=" * 70)
    print()

    print(f"File: {run.get('_file', 'N/A')}")
    print(f"Started:  {format_timestamp(run.get('run_started_at', 'N/A'))}")
    print(f"Finished: {format_timestamp(run.get('run_finished_at', 'N/A'))}")
    print(f"Status: {run.get('status', 'unknown')}")
    print(f"Exit Code: {run.get('exit_code', 'N/A')}")
    print()

    print("Configuration:")
    print(f"  Dry Run: {run.get('dry_run', False)}")
    print(f"  Max Games: {run.get('max_games', 'unlimited')}")
    print(f"  Target Date: {run.get('target_date', 'any')}")
    print(f"  Min Match Rate: {run.get('min_match_rate_pct', 0)}%")
    print()

    print("Results:")
    print(f"  Parsed Games: {run.get('parsed_games', 0)}")
    print(f"  Matched Games: {run.get('matched_games', 0)}")
    print(f"  Matched Rows: {run.get('matched_rows', 0)}")
    print(f"  Updated Rows: {run.get('updated_rows', 0)}")
    print(f"  Match Rate: {run.get('match_rate_pct', 0):.2f}%")
    print(f"  Row Coverage: {run.get('row_coverage_pct', 0):.2f}%")
    print()

    diag = run.get("diagnostics", {})
    print("Scrape Diagnostics:")
    print(f"  Source: {diag.get('source', 'N/A')}")
    print(f"  Next Data Splits: {diag.get('next_data_splits', 0)}")
    print(f"  Matchup Refs Found: {diag.get('matchup_refs_found', 0)}")
    print(f"  Consensus Pages Fetched: {diag.get('consensus_pages_fetched', 0)}")
    print(f"  Consensus Splits Parsed: {diag.get('consensus_splits_parsed', 0)}")
    print(f"  No Consensus Pages: {diag.get('no_consensus_pages', 0)}")
    print(f"  Parse Failures: {diag.get('parse_failures', 0)}")
    print(f"  HTTP Failures: {diag.get('http_failures', 0)}")
    print(f"  Skipped by Date: {diag.get('skipped_by_date', 0)}")
    print()

    unmatched = run.get("unmatched_games", [])
    if unmatched:
        print(f"Unmatched Games ({len(unmatched)}):")
        for game in unmatched[:10]:
            print(f"  - {game}")
        if len(unmatched) > 10:
            print(f"  ... and {len(unmatched) - 10} more")
        print()

    print("=" * 70)


def print_comparison(runs: List[Dict[str, Any]]) -> None:
    """Print comparison analysis across multiple runs."""
    if len(runs) < 2:
        print("Need at least 2 runs for comparison.")
        return

    print("=" * 70)
    print("Pilot Run Comparison Analysis")
    print("=" * 70)
    print()

    # Group by date
    by_date = defaultdict(list)
    for run in runs:
        started = run.get("run_started_at", "")
        try:
            date = started.split("T")[0]
            by_date[date].append(run)
        except (IndexError, AttributeError):
            by_date["unknown"].append(run)

    print(f"Date Range: {min(by_date.keys())} to {max(by_date.keys())}")
    print(f"Total Runs: {len(runs)}")
    print(f"Unique Dates: {len(by_date)}")
    print()

    # Analyze patterns
    print("Patterns:")

    # Success rate
    successful = [r for r in runs if r.get("status") in ["ok", "ok_dry_run"]]
    success_rate = len(successful) / len(runs) * 100 if runs else 0
    print(
        f"  Overall Success Rate: {success_rate:.1f}% ({len(successful)}/{len(runs)})"
    )

    # Data availability
    with_data = [r for r in runs if r.get("parsed_games", 0) > 0]
    data_rate = len(with_data) / len(runs) * 100 if runs else 0
    print(f"  Runs with Data: {data_rate:.1f}% ({len(with_data)}/{len(runs)})")

    # Consensus availability trend
    no_consensus_counts = [
        r.get("diagnostics", {}).get("no_consensus_pages", 0) for r in runs
    ]
    if no_consensus_counts:
        avg_no_consensus = sum(no_consensus_counts) / len(no_consensus_counts)
        print(f"  Avg No-Consensus Pages: {avg_no_consensus:.1f}")

    # Best run
    if with_data:
        best = max(with_data, key=lambda r: r.get("match_rate_pct", 0))
        print(f"  Best Run: {format_timestamp(best.get('run_started_at', ''))}")
        print(f"    - {best.get('parsed_games', 0)} games parsed")
        print(f"    - {best.get('match_rate_pct', 0):.1f}% match rate")

    print()

    # Hourly pattern analysis
    hourly_success = defaultdict(lambda: {"total": 0, "with_data": 0})
    for run in runs:
        started = run.get("run_started_at", "")
        try:
            hour = datetime.fromisoformat(started.replace("Z", "+00:00")).hour
            hourly_success[hour]["total"] += 1
            if run.get("parsed_games", 0) > 0:
                hourly_success[hour]["with_data"] += 1
        except (ValueError, AttributeError):
            pass

    if hourly_success:
        print("Hourly Patterns (UTC):")
        print(f"  {'Hour':<6} {'Runs':<6} {'With Data':<10} {'Rate':<8}")
        print("  " + "-" * 35)
        for hour in sorted(hourly_success.keys()):
            stats = hourly_success[hour]
            rate = (
                (stats["with_data"] / stats["total"] * 100) if stats["total"] > 0 else 0
            )
            print(
                f"  {hour:02d}:00 {stats['total']:<6} "
                f"{stats['with_data']:<10} {rate:<8.1f}%"
            )
        print()

    print("=" * 70)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="View and analyze pilot ingestion runs"
    )
    parser.add_argument(
        "path",
        type=str,
        help="Path to pilot run JSON file or directory containing run files",
    )
    parser.add_argument(
        "--latest",
        action="store_true",
        help="Show only the latest run",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Show comparison analysis across all runs",
    )
    parser.add_argument(
        "--output",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )
    args = parser.parse_args()

    path = Path(args.path)

    # Load runs
    if path.is_file():
        run = load_run_file(path)
        if not run:
            print(f"Could not load run file: {path}")
            return 1
        run["_file"] = path.name
        runs = [run]
    elif path.is_dir():
        runs = load_all_runs(path)
    else:
        print(f"Path not found: {path}")
        return 1

    if not runs:
        print("No pilot runs found.")
        return 1

    # Output
    if args.output == "json":
        print(json.dumps(runs, indent=2))
        return 0

    # Text output
    if args.latest:
        print_latest(runs)
    elif args.compare:
        print_comparison(runs)
    else:
        print_summary(runs)

    return 0


if __name__ == "__main__":
    sys.exit(main())
