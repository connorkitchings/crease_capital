from datetime import datetime, timedelta
from decimal import Decimal

from scripts.report_split_coverage import _build_report, _latest_rows_by_outcome
from src.database.models import LineSnapshot


def _snapshot(
    *,
    game_id: str,
    game_date: datetime,
    home_team: str,
    away_team: str,
    outcome_type: str,
    timestamp: datetime,
    tickets_pct: Decimal | None,
    handle_pct: Decimal | None,
) -> LineSnapshot:
    return LineSnapshot(
        game_id=game_id,
        game_date=game_date,
        home_team=home_team,
        away_team=away_team,
        market_type="moneyline",
        outcome_type=outcome_type,
        current_line=Decimal("-110"),
        open_line=None,
        tickets_pct=tickets_pct,
        handle_pct=handle_pct,
        source="odds_api",
        timestamp=timestamp,
        validation_status="passed",
    )


def test_latest_rows_by_outcome_keeps_most_recent_timestamp():
    now = datetime(2026, 2, 16, 15, 0, 0)
    game_date = datetime(2026, 2, 16, 19, 0, 0)

    older_home = _snapshot(
        game_id="game-1",
        game_date=game_date,
        home_team="Boston Bruins",
        away_team="New York Rangers",
        outcome_type="home",
        timestamp=now - timedelta(minutes=20),
        tickets_pct=None,
        handle_pct=None,
    )
    latest_home = _snapshot(
        game_id="game-1",
        game_date=game_date,
        home_team="Boston Bruins",
        away_team="New York Rangers",
        outcome_type="home",
        timestamp=now,
        tickets_pct=Decimal("61"),
        handle_pct=Decimal("59"),
    )
    away = _snapshot(
        game_id="game-1",
        game_date=game_date,
        home_team="Boston Bruins",
        away_team="New York Rangers",
        outcome_type="away",
        timestamp=now,
        tickets_pct=Decimal("39"),
        handle_pct=Decimal("41"),
    )

    latest = _latest_rows_by_outcome([older_home, latest_home, away])

    assert len(latest) == 2
    home_row = next(row for row in latest if row.outcome_type == "home")
    assert home_row.timestamp == now
    assert home_row.tickets_pct == Decimal("61")


def test_build_report_computes_row_and_game_coverage():
    now = datetime(2026, 2, 16, 15, 0, 0)
    game_date = datetime(2026, 2, 16, 19, 0, 0)

    game_one_home = _snapshot(
        game_id="game-1",
        game_date=game_date,
        home_team="Boston Bruins",
        away_team="New York Rangers",
        outcome_type="home",
        timestamp=now,
        tickets_pct=Decimal("61"),
        handle_pct=Decimal("59"),
    )
    game_one_away = _snapshot(
        game_id="game-1",
        game_date=game_date,
        home_team="Boston Bruins",
        away_team="New York Rangers",
        outcome_type="away",
        timestamp=now,
        tickets_pct=Decimal("39"),
        handle_pct=Decimal("41"),
    )
    game_two_home = _snapshot(
        game_id="game-2",
        game_date=game_date,
        home_team="Toronto Maple Leafs",
        away_team="Montreal Canadiens",
        outcome_type="home",
        timestamp=now,
        tickets_pct=None,
        handle_pct=None,
    )
    game_two_away = _snapshot(
        game_id="game-2",
        game_date=game_date,
        home_team="Toronto Maple Leafs",
        away_team="Montreal Canadiens",
        outcome_type="away",
        timestamp=now,
        tickets_pct=None,
        handle_pct=None,
    )

    report = _build_report(
        latest_rows=[game_one_home, game_one_away, game_two_home, game_two_away],
        start_date=now - timedelta(days=1),
        end_date=now,
        max_unenriched=10,
    )

    totals = report["totals"]
    assert totals["latest_moneyline_rows"] == 4
    assert totals["enriched_latest_rows"] == 2
    assert totals["row_coverage_pct"] == 50.0
    assert totals["games"] == 2
    assert totals["games_with_any_enrichment"] == 1
    assert totals["fully_enriched_games"] == 1
    assert totals["game_coverage_any_pct"] == 50.0
    assert totals["game_coverage_full_pct"] == 50.0
    assert len(report["sample_unenriched_games"]) == 1
