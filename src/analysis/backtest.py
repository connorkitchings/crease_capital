"""Backtesting framework for Crease Signals.

Provides tools to evaluate signal performance on historical data.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from src.analysis.signal_mvp import SignalDetector
from src.database.models import DetectedSignal, GameResult, LineSnapshot


@dataclass
class BacktestResult:
    """Results from a backtest run."""

    # Time range
    start_date: datetime
    end_date: datetime

    # Signal counts
    total_signals: int

    # Confidence breakdown
    high_confidence_signals: int  # confidence >= 3.0
    medium_confidence_signals: int  # 1.5 <= confidence < 3.0
    low_confidence_signals: int  # confidence < 1.5

    # Game coverage
    unique_games: int

    # Outcome evaluation
    resolved_signals: int
    unresolved_signals: int
    wins: int
    losses: int
    pushes: int
    win_rate: float
    roi_units: float

    # Metadata
    parameters: Dict = field(default_factory=dict)
    generated_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization."""
        return {
            "generated_at": self.generated_at.isoformat(),
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "total_signals": self.total_signals,
            "high_confidence_signals": self.high_confidence_signals,
            "medium_confidence_signals": self.medium_confidence_signals,
            "low_confidence_signals": self.low_confidence_signals,
            "unique_games": self.unique_games,
            "resolved_signals": self.resolved_signals,
            "unresolved_signals": self.unresolved_signals,
            "wins": self.wins,
            "losses": self.losses,
            "pushes": self.pushes,
            "win_rate": self.win_rate,
            "roi_units": self.roi_units,
            "parameters": self.parameters,
        }


class SignalBacktester:
    """
    Backtesting engine for Crease Signals.

    Simulates running the signal detector over historical data
    and collects performance statistics.
    """

    # Confidence thresholds
    HIGH_CONFIDENCE = Decimal("3.0")
    MEDIUM_CONFIDENCE = Decimal("1.5")

    def __init__(
        self,
        ticket_threshold: Decimal = Decimal("40"),
        line_movement_min: Decimal = Decimal("10"),
        lookback_minutes: int = 30,
    ):
        """
        Initialize backtester with signal parameters.

        Args:
            ticket_threshold: Max ticket percentage for signal
            line_movement_min: Minimum line movement in cents
            lookback_minutes: How far back to compare lines
        """
        self.detector = SignalDetector(
            ticket_threshold=ticket_threshold, line_movement_min=line_movement_min
        )
        self.lookback_minutes = lookback_minutes
        self.parameters = {
            "ticket_threshold": float(ticket_threshold),
            "line_movement_min": float(line_movement_min),
            "lookback_minutes": lookback_minutes,
        }

    def run_backtest(
        self,
        session: Session,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> BacktestResult:
        """
        Run backtest over specified time period.

        Args:
            session: Database session
            start_date: Start of backtest period (default: earliest data)
            end_date: End of backtest period (default: latest data)

        Returns:
            BacktestResult with statistics
        """
        # Determine time range from data if not specified
        if not start_date or not end_date:
            date_range = self._get_date_range(session)
            start_date = start_date or date_range[0]
            end_date = end_date or date_range[1]

        print(f"Running backtest from {start_date} to {end_date}")

        # Get all signals in time range
        signals = self._collect_historical_signals(session, start_date, end_date)

        print(f"Collected {len(signals)} signals")

        # Calculate statistics
        result = self._calculate_statistics(session, signals, start_date, end_date)

        return result

    def _get_date_range(self, session: Session) -> tuple:
        """Get min and max timestamps from data."""
        from sqlalchemy import func

        min_ts = session.query(func.min(LineSnapshot.timestamp)).scalar()
        max_ts = session.query(func.max(LineSnapshot.timestamp)).scalar()

        if not min_ts or not max_ts:
            # Default to last 7 days if no data
            max_ts = datetime.utcnow()
            min_ts = max_ts - timedelta(days=7)

        return (min_ts, max_ts)

    def _collect_historical_signals(
        self, session: Session, start_date: datetime, end_date: datetime
    ) -> List[DetectedSignal]:
        """
        Collect all signals that would have fired in the time range.

        This simulates running the detector at each point in time.
        """
        # For MVP: just detect on current data
        # In full implementation, would iterate through time windows
        signals = []

        # Get snapshots in time range
        snapshots = (
            session.query(LineSnapshot)
            .filter(
                LineSnapshot.timestamp >= start_date, LineSnapshot.timestamp <= end_date
            )
            .order_by(LineSnapshot.timestamp)
            .all()
        )

        if not snapshots:
            return signals

        # Group by timestamp (simulating detection runs)
        timestamps = sorted(set(s.timestamp for s in snapshots))

        for ts in timestamps:
            # Get signals as of this timestamp
            ts_signals = self._detect_at_timestamp(session, ts)
            signals.extend(ts_signals)

        return signals

    def _detect_at_timestamp(
        self, session: Session, timestamp: datetime
    ) -> List[DetectedSignal]:
        """Detect signals as of a specific timestamp."""
        signals = []

        # Get latest snapshot per game as of this timestamp
        latest = self._get_snapshots_at_time(session, timestamp)

        for current in latest:
            # Get previous snapshot for comparison
            previous = self._get_previous_snapshot(session, current, timestamp)

            if not previous:
                continue

            # Evaluate signal
            signal_data = self.detector._evaluate_signal(current, previous)

            if signal_data:
                # Convert to database model
                signal = DetectedSignal(
                    signal_type="crease_rlm_v1",
                    game_id=signal_data.game_id,
                    home_team=signal_data.home_team,
                    away_team=signal_data.away_team,
                    market_type=signal_data.market_type,
                    outcome_type=signal_data.outcome_type,
                    current_line=signal_data.current_line,
                    previous_line=signal_data.previous_line,
                    line_delta=signal_data.line_delta,
                    tickets_pct=signal_data.tickets_pct,
                    handle_pct=signal_data.handle_pct,
                    confidence_score=signal_data.confidence_score,
                    detected_at=signal_data.detected_at,
                    game_date=current.game_date,
                )
                signals.append(signal)

        return signals

    def _get_snapshots_at_time(
        self, session: Session, timestamp: datetime
    ) -> List[LineSnapshot]:
        """Get the latest snapshot for each game as of timestamp."""
        from sqlalchemy import func

        # Subquery: max timestamp per game/market/outcome <= given timestamp
        subq = (
            session.query(
                LineSnapshot.game_id,
                LineSnapshot.market_type,
                LineSnapshot.outcome_type,
                func.max(LineSnapshot.timestamp).label("max_ts"),
            )
            .filter(LineSnapshot.timestamp <= timestamp)
            .group_by(
                LineSnapshot.game_id,
                LineSnapshot.market_type,
                LineSnapshot.outcome_type,
            )
            .subquery()
        )

        # Join to get full records
        latest = (
            session.query(LineSnapshot)
            .join(
                subq,
                (LineSnapshot.game_id == subq.c.game_id)
                & (LineSnapshot.market_type == subq.c.market_type)
                & (LineSnapshot.outcome_type == subq.c.outcome_type)
                & (LineSnapshot.timestamp == subq.c.max_ts),
            )
            .all()
        )

        return latest

    def _get_previous_snapshot(
        self, session: Session, current: LineSnapshot, before_time: datetime
    ) -> Optional[LineSnapshot]:
        """Get snapshot before current one."""
        cutoff = before_time - timedelta(minutes=self.lookback_minutes)

        previous = (
            session.query(LineSnapshot)
            .filter(
                LineSnapshot.game_id == current.game_id,
                LineSnapshot.market_type == current.market_type,
                LineSnapshot.outcome_type == current.outcome_type,
                LineSnapshot.timestamp < current.timestamp,
                LineSnapshot.timestamp >= cutoff,
            )
            .order_by(LineSnapshot.timestamp.desc())
            .first()
        )

        return previous

    def _calculate_statistics(
        self,
        session: Session,
        signals: List[DetectedSignal],
        start_date: datetime,
        end_date: datetime,
    ) -> BacktestResult:
        """Calculate backtest statistics."""
        total = len(signals)

        # Confidence breakdown
        high = sum(1 for s in signals if s.confidence_score >= self.HIGH_CONFIDENCE)
        medium = sum(
            1
            for s in signals
            if self.MEDIUM_CONFIDENCE <= s.confidence_score < self.HIGH_CONFIDENCE
        )
        low = sum(1 for s in signals if s.confidence_score < self.MEDIUM_CONFIDENCE)

        # Unique games
        unique_games = len(set(s.game_id for s in signals))
        (
            resolved,
            unresolved,
            wins,
            losses,
            pushes,
            roi_units,
        ) = self._evaluate_outcomes(session, signals)

        win_rate = 0.0
        if resolved > 0:
            win_rate = round((wins / resolved) * 100, 2)

        return BacktestResult(
            start_date=start_date,
            end_date=end_date,
            total_signals=total,
            high_confidence_signals=high,
            medium_confidence_signals=medium,
            low_confidence_signals=low,
            unique_games=unique_games,
            resolved_signals=resolved,
            unresolved_signals=unresolved,
            wins=wins,
            losses=losses,
            pushes=pushes,
            win_rate=win_rate,
            roi_units=float(round(roi_units, 4)),
            parameters=self.parameters,
        )

    def _evaluate_outcomes(
        self, session: Session, signals: List[DetectedSignal]
    ) -> Tuple[int, int, int, int, int, Decimal]:
        """Evaluate signal outcomes against finished game results."""
        if not signals:
            return (0, 0, 0, 0, 0, Decimal("0"))

        game_ids = sorted(set(signal.game_id for signal in signals))
        results = (
            session.query(GameResult)
            .filter(GameResult.game_id.in_(game_ids))
            .order_by(GameResult.fetched_at.desc())
            .all()
        )

        results_by_game: Dict[str, GameResult] = {}
        for result in results:
            # Keep most recent fetch per game.
            if result.game_id in results_by_game:
                continue
            results_by_game[result.game_id] = result

        return self._compute_outcome_metrics(signals, results_by_game)

    def _compute_outcome_metrics(
        self, signals: List[DetectedSignal], results_by_game: Dict[str, GameResult]
    ) -> Tuple[int, int, int, int, int, Decimal]:
        """Compute W/L/P and ROI metrics using matched game results."""
        resolved = 0
        unresolved = 0
        wins = 0
        losses = 0
        pushes = 0
        roi_units = Decimal("0")

        for signal in signals:
            result = results_by_game.get(signal.game_id)
            if not result:
                unresolved += 1
                continue

            if result.status != "finished":
                unresolved += 1
                continue

            if result.winner not in {"home", "away"}:
                resolved += 1
                pushes += 1
                continue

            resolved += 1
            if result.winner == signal.outcome_type:
                wins += 1
                roi_units += self._unit_profit(Decimal(signal.current_line))
            elif result.winner in {"home", "away"}:
                losses += 1
                roi_units -= Decimal("1")
            else:
                pushes += 1

        return resolved, unresolved, wins, losses, pushes, roi_units

    @staticmethod
    def _unit_profit(american_odds: Decimal) -> Decimal:
        """Calculate 1-unit win profit for American odds."""
        if american_odds > 0:
            return american_odds / Decimal("100")
        if american_odds < 0:
            return Decimal("100") / abs(american_odds)
        return Decimal("0")


def format_backtest_report(result: BacktestResult) -> str:
    """Format backtest results as readable report."""
    lines = [
        "=" * 60,
        "CREASE SIGNAL BACKTEST RESULTS",
        "=" * 60,
        "",
        f"Period: {result.start_date.date()} to {result.end_date.date()}",
        f"Generated: {result.generated_at}",
        "",
        "Parameters:",
        f"  Ticket Threshold: {result.parameters.get('ticket_threshold', 'N/A')}%",
        f"  Min Line Movement: "
        f"{result.parameters.get('line_movement_min', 'N/A')} cents",
        f"  Lookback: {result.parameters.get('lookback_minutes', 'N/A')} minutes",
        "",
        "Results:",
        f"  Total Signals: {result.total_signals}",
        f"  Unique Games: {result.unique_games}",
        f"  Resolved Signals: {result.resolved_signals}",
        f"  Unresolved Signals: {result.unresolved_signals}",
        f"  Wins/Losses/Pushes: {result.wins}/{result.losses}/{result.pushes}",
        f"  Win Rate: {result.win_rate:.2f}%",
        f"  ROI (units): {result.roi_units:+.4f}",
        "",
        "By Confidence:",
    ]

    # Calculate percentages
    total = result.total_signals
    if total > 0:
        high_pct = result.high_confidence_signals / total * 100
        med_pct = result.medium_confidence_signals / total * 100
        low_pct = result.low_confidence_signals / total * 100
        high_str = f"{result.high_confidence_signals:4d} ({high_pct:.1f}%)"
        med_str = f"{result.medium_confidence_signals:4d} ({med_pct:.1f}%)"
        low_str = f"{result.low_confidence_signals:4d} ({low_pct:.1f}%)"
        lines.extend(
            [
                f"  High (≥3.0):    {high_str}",
                f"  Medium (1.5-3): {med_str}",
                f"  Low (<1.5):     {low_str}",
            ]
        )
    else:
        lines.extend(
            [
                f"  High (≥3.0):    {result.high_confidence_signals:4d} (0.0%)",
                f"  Medium (1.5-3): {result.medium_confidence_signals:4d} (0.0%)",
                f"  Low (<1.5):     {result.low_confidence_signals:4d} (0.0%)",
            ]
        )

    lines.extend(
        [
            "",
            "=" * 60,
        ]
    )

    return "\n".join(lines)
