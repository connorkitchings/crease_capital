#!/usr/bin/env python3
"""
CLI script to ingest NHL betting splits from Covers.

Usage:
    python scripts/ingest_splits.py
    python scripts/ingest_splits.py --dry-run
    python scripts/ingest_splits.py --max-games 5
    python scripts/ingest_splits.py --date 2026-02-16

Environment Variables:
    POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT
"""

import argparse
import json
import sys
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database.connection import get_db_session
from src.database.models import LineSnapshot
from src.ingestion.covers_scraper import (
    CoversGameSplit,
    CoversScrapeDiagnostics,
    CoversScraper,
)


def _pct_str(value: Decimal) -> str:
    return f"{value:.1f}%"


def _is_valid_pct(value: Decimal) -> bool:
    return Decimal("0") <= value <= Decimal("100")


def _safe_match_rate(matched: int, total: int) -> float:
    if total <= 0:
        return 0.0
    return round((matched / total) * 100, 2)


def _write_report(report_json: Optional[str], report: Dict[str, Any]) -> None:
    if not report_json:
        return

    output_path = Path(report_json)
    if output_path.parent and output_path.parent != Path("."):
        output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote split ingestion report to {output_path}")


def _report_payload(
    *,
    run_started_at: datetime,
    run_finished_at: datetime,
    dry_run: bool,
    max_games: Optional[int],
    target_date: Optional[datetime],
    diagnostics: CoversScrapeDiagnostics,
    parsed_games: int,
    matched_games: int,
    matched_rows: int,
    updated_rows: int,
    unmatched_games: List[str],
    min_match_rate: float,
    status: str,
    exit_code: int,
) -> Dict[str, Any]:
    return {
        "run_started_at": run_started_at.isoformat(),
        "run_finished_at": run_finished_at.isoformat(),
        "dry_run": dry_run,
        "max_games": max_games,
        "target_date": target_date.date().isoformat() if target_date else None,
        "status": status,
        "exit_code": exit_code,
        "min_match_rate_pct": min_match_rate,
        "diagnostics": {
            "source": diagnostics.source,
            "next_data_splits": diagnostics.next_data_splits,
            "matchup_refs_found": diagnostics.matchup_refs_found,
            "consensus_pages_fetched": diagnostics.consensus_pages_fetched,
            "consensus_splits_parsed": diagnostics.consensus_splits_parsed,
            "no_consensus_pages": diagnostics.no_consensus_pages,
            "parse_failures": diagnostics.parse_failures,
            "http_failures": diagnostics.http_failures,
            "skipped_by_date": diagnostics.skipped_by_date,
        },
        "parsed_games": parsed_games,
        "matched_games": matched_games,
        "matched_rows": matched_rows,
        "updated_rows": updated_rows,
        "unmatched_games_count": len(unmatched_games),
        "unmatched_games": unmatched_games,
        "match_rate_pct": _safe_match_rate(matched_games, parsed_games),
        "row_coverage_pct": _safe_match_rate(matched_rows, parsed_games * 2),
    }


def _latest_snapshot_for_side(
    session,
    split: CoversGameSplit,
    outcome_type: str,
    target_date: Optional[datetime] = None,
) -> Optional[LineSnapshot]:
    query = session.query(LineSnapshot).filter(
        LineSnapshot.market_type == "moneyline",
        LineSnapshot.outcome_type == outcome_type,
        LineSnapshot.home_team == split.home_team,
        LineSnapshot.away_team == split.away_team,
    )

    if target_date:
        start = datetime.combine(target_date.date(), time.min)
        end = start + timedelta(days=1)
        query = query.filter(
            LineSnapshot.game_date >= start, LineSnapshot.game_date < end
        )

    if split.game_date:
        start = datetime.combine(split.game_date.date(), time.min)
        end = start + timedelta(days=1)
        query = query.filter(
            LineSnapshot.game_date >= start, LineSnapshot.game_date < end
        )

    return query.order_by(LineSnapshot.timestamp.desc()).first()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Ingest NHL ticket/handle splits from Covers and enrich line snapshots"
        )
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview parsed splits without updating database",
    )
    parser.add_argument(
        "--max-games",
        type=int,
        help="Limit number of parsed games processed (useful for smoke tests)",
    )
    parser.add_argument(
        "--date",
        type=str,
        help="Restrict matching to this game date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--report-json",
        type=str,
        help="Write structured ingestion diagnostics report to this JSON path",
    )
    parser.add_argument(
        "--min-match-rate",
        type=float,
        default=0.0,
        help="Fail run if matched game rate is below this percentage (default: 0)",
    )
    parser.add_argument(
        "--unmatched-limit",
        type=int,
        default=20,
        help="Max unmatched games to print in stdout (default: 20)",
    )
    args = parser.parse_args()

    target_date = None
    if args.date:
        target_date = datetime.strptime(args.date, "%Y-%m-%d")

    run_started_at = datetime.now()
    print(f"[{run_started_at}] Starting Covers splits ingestion...")
    print(f"  Dry run: {args.dry_run}")
    if args.max_games:
        print(f"  Max games: {args.max_games}")
    if target_date:
        print(f"  Target date: {target_date.date()}")
    if args.min_match_rate > 0:
        print(f"  Min match rate: {args.min_match_rate:.2f}%")
    print()

    scraper = CoversScraper()
    splits, diagnostics = scraper.get_game_splits_with_diagnostics(date=target_date)
    if args.max_games:
        splits = splits[: args.max_games]

    print("Scrape diagnostics:")
    print(f"  Source: {diagnostics.source}")
    if diagnostics.source == "matchups_fallback":
        print(
            "  Matchups found / consensus pages fetched / no-consensus pages: "
            f"{diagnostics.matchup_refs_found}/"
            f"{diagnostics.consensus_pages_fetched}/"
            f"{diagnostics.no_consensus_pages}"
        )
    print()

    if not splits:
        print("No split records parsed from Covers.")
        run_finished_at = datetime.now()
        exit_code = 0 if args.dry_run else 1
        report = _report_payload(
            run_started_at=run_started_at,
            run_finished_at=run_finished_at,
            dry_run=args.dry_run,
            max_games=args.max_games,
            target_date=target_date,
            diagnostics=diagnostics,
            parsed_games=0,
            matched_games=0,
            matched_rows=0,
            updated_rows=0,
            unmatched_games=[],
            min_match_rate=args.min_match_rate,
            status="no_splits",
            exit_code=exit_code,
        )
        _write_report(args.report_json, report)
        return exit_code

    print(f"Parsed {len(splits)} game split records:")
    for split in splits:
        print(
            "  "
            f"{split.away_team} @ {split.home_team} | "
            f"Home(tkt={_pct_str(split.home_tickets_pct)}, "
            f"hdl={_pct_str(split.home_handle_pct)}) | "
            f"Away(tkt={_pct_str(split.away_tickets_pct)}, "
            f"hdl={_pct_str(split.away_handle_pct)})"
        )
    print()

    for split in splits:
        values = (
            split.home_tickets_pct,
            split.home_handle_pct,
            split.away_tickets_pct,
            split.away_handle_pct,
        )
        if any(not _is_valid_pct(value) for value in values):
            print(
                "ERROR: Invalid percentage values for "
                f"{split.away_team} @ {split.home_team}"
            )
            run_finished_at = datetime.now()
            report = _report_payload(
                run_started_at=run_started_at,
                run_finished_at=run_finished_at,
                dry_run=args.dry_run,
                max_games=args.max_games,
                target_date=target_date,
                diagnostics=diagnostics,
                parsed_games=len(splits),
                matched_games=0,
                matched_rows=0,
                updated_rows=0,
                unmatched_games=[],
                min_match_rate=args.min_match_rate,
                status="invalid_percentages",
                exit_code=1,
            )
            _write_report(args.report_json, report)
            return 1

    matched_games = 0
    matched_rows = 0
    updated_rows = 0
    unmatched_games: List[str] = []

    with get_db_session() as session:
        for split in splits:
            home_row = _latest_snapshot_for_side(
                session=session,
                split=split,
                outcome_type="home",
                target_date=target_date,
            )
            away_row = _latest_snapshot_for_side(
                session=session,
                split=split,
                outcome_type="away",
                target_date=target_date,
            )

            if not home_row and not away_row:
                unmatched_games.append(f"{split.away_team} @ {split.home_team}")
                continue

            game_matched_rows = int(home_row is not None) + int(away_row is not None)
            matched_rows += game_matched_rows

            if home_row:
                if not args.dry_run:
                    home_row.tickets_pct = split.home_tickets_pct
                    home_row.handle_pct = split.home_handle_pct
                    home_row.validation_status = "passed"
                updated_rows += 1

            if away_row:
                if not args.dry_run:
                    away_row.tickets_pct = split.away_tickets_pct
                    away_row.handle_pct = split.away_handle_pct
                    away_row.validation_status = "passed"
                updated_rows += 1

            matched_games += 1

    print(f"Matched games: {matched_games}/{len(splits)}")
    print(f"Matched snapshot rows: {matched_rows}/{len(splits) * 2}")
    print(f"Game match rate: {_safe_match_rate(matched_games, len(splits)):.2f}%")
    print(f"Row coverage rate: {_safe_match_rate(matched_rows, len(splits) * 2):.2f}%")
    if args.dry_run:
        print(f"[DRY RUN] Rows eligible for update: {updated_rows}")
    else:
        print(f"Updated snapshot rows: {updated_rows}")

    if args.min_match_rate > 0:
        match_rate = _safe_match_rate(matched_games, len(splits))
        if match_rate < args.min_match_rate:
            print(
                f"ERROR: Match rate {match_rate:.2f}% is below required "
                f"{args.min_match_rate:.2f}%."
            )
            run_finished_at = datetime.now()
            report = _report_payload(
                run_started_at=run_started_at,
                run_finished_at=run_finished_at,
                dry_run=args.dry_run,
                max_games=args.max_games,
                target_date=target_date,
                diagnostics=diagnostics,
                parsed_games=len(splits),
                matched_games=matched_games,
                matched_rows=matched_rows,
                updated_rows=updated_rows,
                unmatched_games=unmatched_games,
                min_match_rate=args.min_match_rate,
                status="low_match_rate",
                exit_code=3,
            )
            _write_report(args.report_json, report)
            return 3

    if unmatched_games:
        print(f"Unmatched games ({len(unmatched_games)}):")
        for game in unmatched_games[: max(args.unmatched_limit, 0)]:
            print(f"  - {game}")
        if len(unmatched_games) > max(args.unmatched_limit, 0):
            print(
                f"  ... and {len(unmatched_games) - max(args.unmatched_limit, 0)} more"
            )

    # Strict mode: fail if no snapshot rows were enriched.
    if not args.dry_run and updated_rows == 0:
        print("ERROR: No matching line snapshots were enriched with split data.")
        run_finished_at = datetime.now()
        report = _report_payload(
            run_started_at=run_started_at,
            run_finished_at=run_finished_at,
            dry_run=args.dry_run,
            max_games=args.max_games,
            target_date=target_date,
            diagnostics=diagnostics,
            parsed_games=len(splits),
            matched_games=matched_games,
            matched_rows=matched_rows,
            updated_rows=updated_rows,
            unmatched_games=unmatched_games,
            min_match_rate=args.min_match_rate,
            status="no_rows_updated",
            exit_code=2,
        )
        _write_report(args.report_json, report)
        return 2

    run_finished_at = datetime.now()
    status = "ok_dry_run" if args.dry_run else "ok"
    report = _report_payload(
        run_started_at=run_started_at,
        run_finished_at=run_finished_at,
        dry_run=args.dry_run,
        max_games=args.max_games,
        target_date=target_date,
        diagnostics=diagnostics,
        parsed_games=len(splits),
        matched_games=matched_games,
        matched_rows=matched_rows,
        updated_rows=updated_rows,
        unmatched_games=unmatched_games,
        min_match_rate=args.min_match_rate,
        status=status,
        exit_code=0,
    )
    _write_report(args.report_json, report)

    print(f"\n[{run_finished_at}] Covers splits ingestion complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
