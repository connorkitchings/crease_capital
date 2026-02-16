from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class LineSnapshot(Base):
    """
    Stores snapshots of betting lines from various sources.

    Each record represents the state of a betting market at a specific
    point in time from a specific data source.
    """

    __tablename__ = "line_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Game identification
    game_id = Column(String(64), nullable=False, index=True)
    game_date = Column(DateTime, nullable=False, index=True)

    # Teams
    home_team = Column(String(64), nullable=False)
    away_team = Column(String(64), nullable=False)

    # Market information
    market_type = Column(
        String(32), nullable=False
    )  # 'moneyline', 'puck_line', 'total'
    outcome_type = Column(String(32), nullable=False)  # 'home', 'away', 'over', 'under'

    # Line values
    current_line = Column(
        Numeric(10, 2), nullable=False
    )  # American odds (-110, +150, etc.)
    open_line = Column(Numeric(10, 2), nullable=True)  # Opening line if available

    # Split data (when available)
    tickets_pct = Column(Numeric(5, 2), nullable=True)  # Percentage of tickets (0-100)
    handle_pct = Column(Numeric(5, 2), nullable=True)  # Percentage of money (0-100)

    # Source and timing
    source = Column(String(64), nullable=False)  # 'odds_api', 'covers', 'ev_analytics'
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Metadata
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Validation status (strict mode tracking)
    validation_status = Column(String(32), nullable=False, default="pending")
    validation_errors = Column(String(1024), nullable=True)

    # Indexes for common query patterns
    __table_args__ = (
        # Composite index for finding latest snapshot per game/market
        Index(
            "ix_line_snapshots_game_market_time", "game_id", "market_type", "timestamp"
        ),
        # Composite index for reverse line movement queries
        Index("ix_line_snapshots_splits", "tickets_pct", "handle_pct", "current_line"),
        # Unique constraint to prevent duplicates
        UniqueConstraint(
            "game_id",
            "market_type",
            "outcome_type",
            "source",
            "timestamp",
            name="uq_line_snapshot",
        ),
    )

    def __repr__(self):
        return (
            f"<LineSnapshot(id={self.id}, game_id={self.game_id}, "
            f"market={self.market_type}, line={self.current_line}, "
            f"source={self.source}, time={self.timestamp})>"
        )


class DetectedSignal(Base):
    """
    Stores detected Crease Signals (RLM opportunities).

    Each record represents a triggered signal with full context
    for backtesting and performance tracking.
    """

    __tablename__ = "detected_signals"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Signal identification
    signal_type = Column(String(32), nullable=False, default="crease_rlm_v1")

    # Game context
    game_id = Column(String(64), nullable=False, index=True)
    home_team = Column(String(64), nullable=False)
    away_team = Column(String(64), nullable=False)
    market_type = Column(String(32), nullable=False)
    outcome_type = Column(String(32), nullable=False)  # 'home' or 'away'

    # Line data at detection
    current_line = Column(Numeric(10, 2), nullable=False)
    previous_line = Column(Numeric(10, 2), nullable=False)
    line_delta = Column(Numeric(10, 2), nullable=False)

    # Split data (if available)
    tickets_pct = Column(Numeric(5, 2), nullable=True)
    handle_pct = Column(Numeric(5, 2), nullable=True)

    # Signal quality
    confidence_score = Column(Numeric(5, 2), nullable=False)

    # Timing
    detected_at = Column(DateTime, nullable=False, index=True)
    game_date = Column(DateTime, nullable=False)

    # Tracking
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Indexes for common query patterns
    __table_args__ = (
        # Index for finding signals by game
        Index("ix_detected_signals_game", "game_id", "detected_at"),
        # Index for backtesting queries
        Index("ix_detected_signals_confidence", "confidence_score", "detected_at"),
        # Unique constraint to prevent duplicate signals
        UniqueConstraint(
            "game_id",
            "market_type",
            "outcome_type",
            "detected_at",
            name="uq_detected_signal",
        ),
    )

    def __repr__(self):
        return (
            f"<DetectedSignal(id={self.id}, game_id={self.game_id}, "
            f"type={self.outcome_type}, confidence={self.confidence_score}, "
            f"detected={self.detected_at})>"
        )


class GameResult(Base):
    """
    Stores NHL game results for backtesting.

    Each record represents a completed (or in-progress) game
    with final scores and winner information.
    """

    __tablename__ = "game_results"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Game identification
    game_id = Column(String(64), nullable=False, unique=True, index=True)
    game_date = Column(DateTime, nullable=False, index=True)

    # Teams
    home_team = Column(String(64), nullable=False)
    away_team = Column(String(64), nullable=False)

    # Scores
    home_score = Column(Integer, nullable=False)
    away_score = Column(Integer, nullable=False)

    # Result
    winner = Column(String(10), nullable=False)  # 'home', 'away', or 'tie'
    status = Column(
        String(20), nullable=False
    )  # 'finished', 'in_progress', 'scheduled'

    # Source tracking
    source = Column(String(64), nullable=False, default="nhl_api")
    fetched_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Metadata
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    # Indexes for common query patterns
    __table_args__ = (
        # Index for finding results by date
        Index("ix_game_results_date", "game_date"),
        # Index for finding finished games
        Index("ix_game_results_status", "status", "game_date"),
    )

    def __repr__(self):
        return (
            f"<GameResult(id={self.id}, game_id={self.game_id}, "
            f"{self.away_team} {self.away_score} @ {self.home_team} {self.home_score}, "
            f"status={self.status})>"
        )
