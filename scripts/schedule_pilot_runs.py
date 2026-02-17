#!/usr/bin/env python3
"""
Daily pilot run scheduler for Covers splits ingestion.

Usage:
    python scripts/schedule_pilot_runs.py
    python scripts/schedule_pilot_runs.py --dry-run
    python scripts/schedule_pilot_runs.py --times 10:00,14:00,18:00
"""

import argparse
import json
import subprocess
import sys
import time as time_sleep
from datetime import datetime
from pathlib import Path
from typing import List, Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def run_pilot_ingestion(
    dry_run: bool = True,
    max_games: Optional[int] = None,
    date: Optional[str] = None,
    report_dir: str = "artifacts/pilot_runs",
) -> int:
    """
    Run pilot ingestion and capture diagnostics.

    Args:
        dry_run: If True, run in dry-run mode
        max_games: Limit number of games to process
        date: Target date (YYYY-MM-DD format)
        report_dir: Directory to save report files

    Returns:
        Exit code from ingestion script
    """
    # Generate report filename with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = Path(report_dir) / f"run_{timestamp}.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)

    # Build command
    cmd = [
        "uv",
        "run",
        "python",
        "scripts/ingest_splits.py",
        "--dry-run" if dry_run else "--report-json",
        str(report_path),
    ]

    if max_games:
        cmd.extend(["--max-games", str(max_games)])

    if date:
        cmd.extend(["--date", date])

    print(
        f"Running pilot ingestion at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}..."
    )
    print(f"  Dry run: {dry_run}")
    print(f"  Report: {report_path}")
    if max_games:
        print(f"  Max games: {max_games}")
    if date:
        print(f"  Target date: {date}")
    print()

    # Run command
    result = subprocess.run(cmd, cwd=Path(__file__).parent.parent)

    if result.returncode == 0:
        print("✅ Ingestion completed successfully")
        print(f"   Report saved to: {report_path}")
    else:
        print(f"❌ Ingestion failed with exit code {result.returncode}")

    return result.returncode


def schedule_daily_runs(
    times: List[str],
    dry_run: bool = True,
    max_games: Optional[int] = None,
    date: Optional[str] = None,
) -> None:
    """
    Schedule and run pilot ingestion at specified times.

    Args:
        times: List of times to run (HH:MM format)
        dry_run: If True, run in dry-run mode
        max_games: Limit number of games per run
        date: Target date for all runs
    """
    print("Daily Pilot Run Scheduler")
    print(f"Run times: {', '.join(times)}")
    print(f"Mode: {'dry-run' if dry_run else 'live'}")
    print()

    results = []

    for run_time in times:
        # Wait until scheduled time
        now = datetime.now()
        hour, minute = map(int, run_time.split(":"))
        run_datetime = now.replace(hour=hour, minute=minute, second=0, microsecond=0)

        if now < run_datetime:
            wait_seconds = (run_datetime - now).total_seconds()
            print(f"Waiting {wait_seconds / 60:.1f} minutes until {run_time}...")
            time_sleep.sleep(wait_seconds)

        # Run ingestion
        print(f"\n{'=' * 60}")
        print(f"Scheduled run at {run_time}")
        print(f"{'=' * 60}")

        exit_code = run_pilot_ingestion(
            dry_run=dry_run,
            max_games=max_games,
            date=date,
        )

        results.append(
            {
                "time": run_time,
                "exit_code": exit_code,
                "timestamp": datetime.now().isoformat(),
            }
        )

    # Print summary
    print(f"\n{'=' * 60}")
    print("Daily Run Summary")
    print(f"{'=' * 60}")

    successful = sum(1 for r in results if r["exit_code"] == 0)
    failed = len(results) - successful

    for result in results:
        status = "✅ PASSED" if result["exit_code"] == 0 else "❌ FAILED"
        print(f"  {result['time']}: {status}")

    print(f"\nTotal: {len(results)}")
    print(f"  Passed: {successful}")
    print(f"  Failed: {failed}")

    # Save summary
    summary_path = (
        Path("artifacts/pilot_runs")
        / f"summary_{datetime.now().strftime('%Y%m%d')}.json"
    )
    with open(summary_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nSummary saved to: {summary_path}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Schedule daily pilot runs for Covers splits ingestion"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Run in dry-run mode (default: True)",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Run in live mode (write to database)",
    )
    parser.add_argument(
        "--times",
        type=str,
        default="10:00,14:00,18:00",
        help="Comma-separated list of run times (HH:MM format)",
    )
    parser.add_argument(
        "--max-games",
        type=int,
        help="Limit number of games to process per run",
    )
    parser.add_argument(
        "--date",
        type=str,
        help="Target date for all runs (YYYY-MM-DD format)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run once immediately instead of scheduling multiple times",
    )
    args = parser.parse_args()

    # Handle live vs dry-run
    if args.live:
        args.dry_run = False

    # Parse times
    times = [t.strip() for t in args.times.split(",")]

    # Validate times
    for t in times:
        try:
            hour, minute = map(int, t.split(":"))
            if not (0 <= hour <= 23) or not (0 <= minute <= 59):
                print(f"Error: Invalid time format: {t}", file=sys.stderr)
                return 1
        except ValueError:
            print(f"Error: Invalid time format: {t}", file=sys.stderr)
            return 1

    # Run once or schedule multiple
    if args.once:
        return run_pilot_ingestion(
            dry_run=args.dry_run,
            max_games=args.max_games,
            date=args.date,
        )
    else:
        schedule_daily_runs(
            times=times,
            dry_run=args.dry_run,
            max_games=args.max_games,
            date=args.date,
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
