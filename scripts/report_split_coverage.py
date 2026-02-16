#!/usr/bin/env python3
"""Report split enrichment coverage for latest moneyline snapshots.

Usage:
    python scripts/report_split_coverage.py
    python scripts/report_split_coverage.py --days 14
    python scripts/report_split_coverage.py --date 2026-02-16 --json
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any, Dict, List, Tuple

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database.connection import get_db_session
from src.database.models import LineSnapshot


def _pct(part: int, whole: int) -> float:
    if whole <= 0:
        return 0.0
    return round((part / whole) * 100, 2)


def _is_enriched(row: LineSnapshot) -> bool:
    return row.tickets_pct is not None and row.handle_pct is not None


def _latest_rows_by_outcome(rows: List[LineSnapshot]) -> List[LineSnapshot]:
    latest: Dict[Tuple[str, str, str], LineSnapshot] = {}
    for row in rows:
        key = (row.game_id, row.market_type, row.outcome_type)
        current = latest.get(key)
        if not current or row.timestamp > current.timestamp:
            latest[key] = row
    return list(latest.values())


def _build_report(
    latest_rows: List[LineSnapshot],
    start_date: datetime,
    end_date: datetime,
    max_unenriched: int,
) -> Dict[str, Any]:
    games: Dict[Tuple[str, str, str], Dict[str, Any]] = {}

    for row in latest_rows:
        game_key = (
            row.game_id,
            row.home_team,
            row.away_team,
        )
        if game_key not in games:
            games[game_key] = {
                "game_id": row.game_id,
                "game_date": row.game_date.date().isoformat(),
                "home_team": row.home_team,
                "away_team": row.away_team,
                "total_rows": 0,
                "enriched_rows": 0,
            }

        games[game_key]["total_rows"] += 1
        if _is_enriched(row):
            games[game_key]["enriched_rows"] += 1

    game_values = list(games.values())

    total_rows = len(latest_rows)
    enriched_rows = sum(1 for row in latest_rows if _is_enriched(row))

    total_games = len(game_values)
    games_with_any_enrichment = sum(
        1 for game in game_values if game["enriched_rows"] > 0
    )
    fully_enriched_games = sum(
        1 for game in game_values if game["enriched_rows"] == game["total_rows"]
    )

    by_date: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {
            "games": 0,
            "games_with_any_enrichment": 0,
            "fully_enriched_games": 0,
            "rows": 0,
            "enriched_rows": 0,
        }
    )
    for game in game_values:
        date_bucket = game["game_date"]
        by_date[date_bucket]["games"] += 1
        by_date[date_bucket]["rows"] += game["total_rows"]
        by_date[date_bucket]["enriched_rows"] += game["enriched_rows"]
        if game["enriched_rows"] > 0:
            by_date[date_bucket]["games_with_any_enrichment"] += 1
        if game["enriched_rows"] == game["total_rows"]:
            by_date[date_bucket]["fully_enriched_games"] += 1

    by_date_rows: List[Dict[str, Any]] = []
    for game_date in sorted(by_date.keys()):
        stats = by_date[game_date]
        by_date_rows.append(
            {
                "game_date": game_date,
                "games": stats["games"],
                "games_with_any_enrichment": stats["games_with_any_enrichment"],
                "fully_enriched_games": stats["fully_enriched_games"],
                "rows": stats["rows"],
                "enriched_rows": stats["enriched_rows"],
                "row_coverage_pct": _pct(stats["enriched_rows"], stats["rows"]),
                "game_coverage_any_pct": _pct(
                    stats["games_with_any_enrichment"], stats["games"]
                ),
                "game_coverage_full_pct": _pct(
                    stats["fully_enriched_games"], stats["games"]
                ),
            }
        )

    unenriched_games = [
        f"{game['game_date']} | {game['away_team']} @ {game['home_team']}"
        for game in sorted(game_values, key=lambda g: (g["game_date"], g["away_team"]))
        if game["enriched_rows"] == 0
    ][: max(max_unenriched, 0)]

    return {
        "generated_at": datetime.utcnow().isoformat(),
        "window": {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        },
        "totals": {
            "latest_moneyline_rows": total_rows,
            "enriched_latest_rows": enriched_rows,
            "row_coverage_pct": _pct(enriched_rows, total_rows),
            "games": total_games,
            "games_with_any_enrichment": games_with_any_enrichment,
            "fully_enriched_games": fully_enriched_games,
            "game_coverage_any_pct": _pct(games_with_any_enrichment, total_games),
            "game_coverage_full_pct": _pct(fully_enriched_games, total_games),
        },
        "by_date": by_date_rows,
        "sample_unenriched_games": unenriched_games,
    }


def _format_report(report: Dict[str, Any]) -> str:
    totals = report["totals"]
    lines = [
        "=" * 60,
        "SPLIT ENRICHMENT COVERAGE",
        "=" * 60,
        "",
        f"Generated: {report['generated_at']}",
        f"Window: {report['window']['start']} -> {report['window']['end']}",
        "",
        "Totals:",
        f"  Latest Moneyline Rows: {totals['latest_moneyline_rows']}",
        f"  Enriched Latest Rows: {totals['enriched_latest_rows']}",
        f"  Row Coverage: {totals['row_coverage_pct']:.2f}%",
        f"  Games: {totals['games']}",
        (
            "  Games w/ Any Enrichment: "
            f"{totals['games_with_any_enrichment']} "
            f"({totals['game_coverage_any_pct']:.2f}%)"
        ),
        (
            "  Fully Enriched Games: "
            f"{totals['fully_enriched_games']} "
            f"({totals['game_coverage_full_pct']:.2f}%)"
        ),
        "",
        "By Date:",
    ]

    for row in report["by_date"]:
        lines.append(
            "  "
            f"{row['game_date']}: games={row['games']}, "
            f"any={row['games_with_any_enrichment']}, "
            f"full={row['fully_enriched_games']}, "
            f"row_cov={row['row_coverage_pct']:.2f}%"
        )

    if report["sample_unenriched_games"]:
        lines.extend(["", "Sample Unenriched Games:"])
        for game in report["sample_unenriched_games"]:
            lines.append(f"  - {game}")

    lines.extend(["", "=" * 60])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Report split-to-snapshot coverage for latest moneyline rows"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Lookback window in days when --date is not provided (default: 7)",
    )
    parser.add_argument(
        "--date",
        type=str,
        help="Restrict to one game date (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print JSON report to stdout",
    )
    parser.add_argument(
        "--output",
        type=str,
        help="Write report JSON to file path",
    )
    parser.add_argument(
        "--max-unenriched",
        type=int,
        default=20,
        help="Max unenriched games to show in text output (default: 20)",
    )
    args = parser.parse_args()

    if args.date:
        target_date = datetime.strptime(args.date, "%Y-%m-%d")
        start_date = datetime.combine(target_date.date(), time.min)
        end_date = start_date + timedelta(days=1)
    else:
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=args.days)

    with get_db_session() as session:
        rows = (
            session.query(LineSnapshot)
            .filter(
                LineSnapshot.market_type == "moneyline",
                LineSnapshot.game_date >= start_date,
                LineSnapshot.game_date < end_date,
            )
            .all()
        )

    latest_rows = _latest_rows_by_outcome(rows)
    report = _build_report(
        latest_rows=latest_rows,
        start_date=start_date,
        end_date=end_date,
        max_unenriched=args.max_unenriched,
    )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(_format_report(report))

    if args.output:
        output_path = Path(args.output)
        if output_path.parent and output_path.parent != Path("."):
            output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Saved coverage report to {output_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
