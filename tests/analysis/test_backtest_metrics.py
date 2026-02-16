import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analysis.backtest import (
    BacktestResult,
    SignalBacktester,
    format_backtest_report,
)
from src.database.models import DetectedSignal, GameResult


def _signal(
    game_id: str, outcome: str, line: str, confidence: str = "2.0"
) -> DetectedSignal:
    return DetectedSignal(
        signal_type="crease_rlm_v1",
        game_id=game_id,
        home_team="Boston Bruins",
        away_team="New York Rangers",
        market_type="moneyline",
        outcome_type=outcome,
        current_line=Decimal(line),
        previous_line=Decimal(line),
        line_delta=Decimal("10"),
        tickets_pct=Decimal("35"),
        handle_pct=Decimal("60"),
        confidence_score=Decimal(confidence),
        detected_at=datetime(2026, 2, 16, 10, 0, 0),
        game_date=datetime(2026, 2, 17, 19, 0, 0),
    )


def _result(game_id: str, winner: str, status: str = "finished") -> GameResult:
    return GameResult(
        game_id=game_id,
        game_date=datetime(2026, 2, 17, 19, 0, 0),
        home_team="Boston Bruins",
        away_team="New York Rangers",
        home_score=3,
        away_score=2,
        winner=winner,
        status=status,
    )


def test_compute_outcome_metrics_tracks_win_loss_and_roi_units():
    backtester = SignalBacktester()
    signals = [
        _signal("g1", "home", "+150", "3.2"),
        _signal("g2", "away", "-120", "1.8"),
    ]
    results = {
        "g1": _result("g1", "home"),
        "g2": _result("g2", "home"),
    }

    resolved, unresolved, wins, losses, pushes, roi_units = (
        backtester._compute_outcome_metrics(signals, results)
    )

    assert resolved == 2
    assert unresolved == 0
    assert wins == 1
    assert losses == 1
    assert pushes == 0
    assert roi_units == Decimal("0.5")


def test_compute_outcome_metrics_tracks_unresolved_and_pushes():
    backtester = SignalBacktester()
    signals = [
        _signal("g1", "home", "+120"),
        _signal("g2", "away", "+110"),
    ]
    results = {
        "g2": _result("g2", "unknown"),
    }

    resolved, unresolved, wins, losses, pushes, roi_units = (
        backtester._compute_outcome_metrics(signals, results)
    )

    assert resolved == 1
    assert unresolved == 1
    assert wins == 0
    assert losses == 0
    assert pushes == 1
    assert roi_units == Decimal("0")


def test_format_backtest_report_includes_outcome_section():
    result = BacktestResult(
        start_date=datetime(2026, 2, 1),
        end_date=datetime(2026, 2, 16),
        total_signals=10,
        high_confidence_signals=2,
        medium_confidence_signals=4,
        low_confidence_signals=4,
        unique_games=9,
        resolved_signals=6,
        unresolved_signals=4,
        wins=4,
        losses=2,
        pushes=0,
        win_rate=66.67,
        roi_units=1.25,
        parameters={
            "ticket_threshold": 40.0,
            "line_movement_min": 10.0,
            "lookback_minutes": 30,
        },
    )

    report = format_backtest_report(result)

    assert "Resolved Signals: 6" in report
    assert "Win Rate: 66.67%" in report
    assert "ROI (units): +1.2500" in report


def test_backtest_result_to_dict_includes_new_metrics():
    result = BacktestResult(
        start_date=datetime(2026, 2, 1),
        end_date=datetime(2026, 2, 16),
        total_signals=5,
        high_confidence_signals=1,
        medium_confidence_signals=3,
        low_confidence_signals=1,
        unique_games=5,
        resolved_signals=3,
        unresolved_signals=2,
        wins=2,
        losses=1,
        pushes=0,
        win_rate=66.67,
        roi_units=0.75,
    )

    payload = result.to_dict()

    assert payload["resolved_signals"] == 3
    assert payload["unresolved_signals"] == 2
    assert payload["wins"] == 2
    assert payload["losses"] == 1
    assert payload["win_rate"] == 66.67
    assert payload["roi_units"] == 0.75
