"""MVP signal detection for Crease Capital.

Minimal implementation of Reverse Line Movement (RLM) detection.
Computes signals on-the-fly without feature storage.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional

from sqlalchemy.orm import Session

from src.database.models import LineSnapshot


@dataclass
class CreaseSignal:
    """A detected Crease Signal (RLM opportunity)."""

    game_id: str
    detected_at: datetime
    home_team: str
    away_team: str
    market_type: str
    outcome_type: str  # 'home' or 'away' - which side the signal is on

    # Line data
    current_line: Decimal
    previous_line: Decimal
    line_delta: Decimal  # Positive = moved in favor of outcome_type

    # Split data (if available)
    tickets_pct: Optional[Decimal]
    handle_pct: Optional[Decimal]

    # Calculated metrics
    confidence_score: Decimal

    # Metadata
    bookmaker_consensus: bool = True  # True if aggregated across bookmakers

    def __repr__(self) -> str:
        team = self.home_team if self.outcome_type == "home" else self.away_team
        return (
            f"<CreaseSignal {team} {self.current_line} "
            f"(Δ{self.line_delta:+.0f}) confidence={self.confidence_score:.2f}>"
        )


class SignalDetector:
    """Detect Crease Signals from line snapshots."""

    # Signal thresholds
    TICKET_THRESHOLD = Decimal("40")  # < 40% tickets
    LINE_MOVEMENT_MIN = Decimal("10")  # >= 10 cents movement

    def __init__(
        self,
        ticket_threshold: Optional[Decimal] = None,
        line_movement_min: Optional[Decimal] = None,
    ):
        """
        Initialize detector with thresholds.

        Args:
            ticket_threshold: Max ticket percentage for signal (default: 40)
            line_movement_min: Min line movement in cents (default: 10)
        """
        self.ticket_threshold = ticket_threshold or self.TICKET_THRESHOLD
        self.line_movement_min = line_movement_min or self.LINE_MOVEMENT_MIN

    def detect_signals(
        self, session: Session, lookback_minutes: int = 30
    ) -> List[CreaseSignal]:
        """
        Detect all Crease Signals from recent snapshots.

        Args:
            session: Database session
            lookback_minutes: How far back to compare for line movement

        Returns:
            List of detected signals, sorted by confidence (highest first)
        """
        signals = []

        # Get latest snapshot for each game/market/outcome
        latest_snapshots = self._get_latest_snapshots(session)

        for current in latest_snapshots:
            # Get previous snapshot for comparison
            previous = self._get_previous_snapshot(session, current, lookback_minutes)

            if not previous:
                continue

            # Check for signal
            signal = self._evaluate_signal(current, previous)
            if signal:
                signals.append(signal)

        # Sort by confidence (highest first)
        signals.sort(key=lambda s: s.confidence_score, reverse=True)

        return signals

    def _get_latest_snapshots(self, session: Session) -> List[LineSnapshot]:
        """
        Get the most recent snapshot for each game/market/outcome.

        Returns:
            List of latest LineSnapshot records
        """
        # Subquery to get max timestamp per game/market/outcome
        from sqlalchemy import func

        subq = (
            session.query(
                LineSnapshot.game_id,
                LineSnapshot.market_type,
                LineSnapshot.outcome_type,
                func.max(LineSnapshot.timestamp).label("max_ts"),
            )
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
        self, session: Session, current: LineSnapshot, lookback_minutes: int
    ) -> Optional[LineSnapshot]:
        """
        Get the snapshot just before the current one (for line movement calc).

        Args:
            session: Database session
            current: Current snapshot
            lookback_minutes: Max time to look back

        Returns:
            Previous LineSnapshot or None
        """
        cutoff = current.timestamp - timedelta(minutes=lookback_minutes)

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

    def _evaluate_signal(
        self, current: LineSnapshot, previous: LineSnapshot
    ) -> Optional[CreaseSignal]:
        """
        Evaluate if this snapshot pair constitutes a Crease Signal.

        Args:
            current: Current snapshot
            previous: Previous snapshot for comparison

        Returns:
            CreaseSignal if triggered, None otherwise
        """
        # Check 1: Ticket threshold (if we have splits data)
        tickets_pct = current.tickets_pct
        if tickets_pct is not None:
            if tickets_pct >= self.ticket_threshold:  # type: ignore
                return None
        else:
            # Without splits data, we can't apply ticket filter
            # Return None or optionally allow all (for testing)
            return None  # Strict: require splits data

        # Check 2: Line movement in favor of this outcome
        # For American odds: moving from +150 to +140 is favorable (lower positive)
        # Moving from -110 to -120 is favorable (more negative)
        current_line_val = current.current_line  # type: ignore
        previous_line_val = previous.current_line  # type: ignore
        line_delta = self._calculate_line_movement(current_line_val, previous_line_val)

        if line_delta < self.line_movement_min:
            return None

        # Calculate confidence score
        handle_pct = current.handle_pct  # type: ignore
        confidence = self._calculate_confidence(tickets_pct, handle_pct, line_delta)

        return CreaseSignal(
            game_id=str(current.game_id),
            detected_at=current.timestamp,  # type: ignore
            home_team=str(current.home_team),
            away_team=str(current.away_team),
            market_type=str(current.market_type),
            outcome_type=str(current.outcome_type),
            current_line=current_line_val,
            previous_line=previous_line_val,
            line_delta=line_delta,
            tickets_pct=tickets_pct,  # type: ignore
            handle_pct=handle_pct,  # type: ignore
            confidence_score=confidence,
        )

    def _calculate_line_movement(self, current: Decimal, previous: Decimal) -> Decimal:
        """
        Calculate favorable line movement in cents.

        For underdogs (positive odds): lower is better (150 -> 140 = +10)
        For favorites (negative odds): more negative is better (-110 -> -120 = +10)

        Args:
            current: Current line
            previous: Previous line

        Returns:
            Movement in cents (positive = favorable)
        """
        if current > 0 and previous > 0:
            # Both positive (underdog): decrease is favorable
            return previous - current
        elif current < 0 and previous < 0:
            # Both negative (favorite): more negative is favorable
            return abs(current) - abs(previous)
        elif previous > 0 and current < 0:
            # Crossed from dog to favorite (rare, big move)
            return abs(current) + previous
        else:
            # Crossed from favorite to dog (unfavorable)
            return Decimal("-999")  # Signal rejection

    def _calculate_confidence(
        self,
        tickets_pct: Optional[Decimal],
        handle_pct: Optional[Decimal],
        line_delta: Decimal,
    ) -> Decimal:
        """
        Calculate confidence score for the signal.

        Formula: (handle_concentration / ticket_percentage) * line_movement_weight

        Args:
            tickets_pct: Percentage of public tickets
            handle_pct: Percentage of money
            line_delta: Line movement in cents

        Returns:
            Confidence score (higher = more confident)
        """
        if not tickets_pct or not handle_pct:
            return Decimal("1.0")  # Neutral if no splits

        # Handle concentration relative to tickets
        # High handle + low tickets = sharp money
        ticket_share = max(tickets_pct, Decimal("1"))  # Avoid div by zero
        handle_concentration = handle_pct / ticket_share

        # Line movement weight (bigger moves = more conviction)
        movement_weight = Decimal("1.0") + (line_delta / Decimal("100"))

        confidence = handle_concentration * movement_weight

        # Cap at reasonable range
        return min(confidence, Decimal("10.0"))


def format_signal_report(signals: List[CreaseSignal]) -> str:
    """
    Format signals as a readable report.

    Args:
        signals: List of detected signals

    Returns:
        Formatted string report
    """
    if not signals:
        return "No Crease Signals detected."

    lines = [
        f"=== Crease Signals Detected: {len(signals)} ===",
        "",
        f"{'Team':<25} {'Market':<12} {'Line':<8} "
        f"{'Δ':<6} {'Tkt%':<6} {'Hdl%':<6} {'Conf':<6}",
        "-" * 80,
    ]

    for sig in signals:
        team = sig.home_team if sig.outcome_type == "home" else sig.away_team
        tkt = f"{sig.tickets_pct:.0f}" if sig.tickets_pct else "N/A"
        hdl = f"{sig.handle_pct:.0f}" if sig.handle_pct else "N/A"

        lines.append(
            f"{team:<25} {sig.market_type:<12} {sig.current_line:<8} "
            f"{sig.line_delta:+.0f}    {tkt:<6} {hdl:<6} {sig.confidence_score:.2f}"
        )

    return "\n".join(lines)
