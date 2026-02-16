# Architecture Decision Record: Database Schema Design

**Status**: Accepted  
**Date**: 2026-02-16  
**Deciders**: Connor Kitchings (DataOps)  

## Context

Crease Capital requires a database to store betting line snapshots for NHL games. The data needs to support:

1. Time-series analysis of line movements
2. Reverse Line Movement (RLM) detection
3. Historical backtesting
4. Real-time dashboard queries

## Decision

We will use **PostgreSQL** with a single primary table `line_snapshots` designed for time-series betting data.

### Schema Design

#### Table: `line_snapshots`

Stores every observed line state with full provenance.

**Core Fields**:
- `id`: Primary key (auto-incrementing)
- `game_id`: External API game identifier
- `game_date`: When the game is scheduled
- `home_team` / `away_team`: Team names
- `market_type`: Type of bet (moneyline, puck_line, total)
- `outcome_type`: Which side (home, away, over, under)
- `current_line`: Current odds in American format
- `open_line`: Opening line (when available)
- `source`: Data origin (odds_api, covers, ev_analytics)
- `timestamp`: When this snapshot was taken

**Splits Data** (for RLM detection):
- `tickets_pct`: Percentage of public tickets
- `handle_pct`: Percentage of money bet

**Validation Tracking**:
- `validation_status`: pending, passed, failed
- `validation_errors`: Error messages if failed

**Audit Fields**:
- `created_at`: Record creation time
- `updated_at`: Last modification time

### Key Design Decisions

#### 1. Single Table vs. Normalized Schema

**Decision**: Use a single wide table rather than normalized tables.

**Rationale**:
- Query patterns are primarily time-series lookups by game_id
- Simpler for analytical queries
- Denormalized team names avoid joins for dashboard display
- Splits data is sparse (not all sources provide it), so nullable columns are appropriate

**Trade-offs**:
- (+) Simpler queries, better read performance
- (+) No JOINs needed for common access patterns
- (-) Some data duplication (team names repeated)
- (-) Harder to update team metadata centrally

#### 2. Composite Unique Constraint

```sql
UNIQUE(game_id, market_type, outcome_type, source, timestamp)
```

**Rationale**:
- Prevents duplicate snapshots from the same source at the same time
- Allows multiple bookmakers (different sources) for same game/time
- Timestamp granularity captures line movements within polling windows

#### 3. Index Strategy

**Created Indexes**:
1. `ix_line_snapshots_game_id`: Fast lookups by game
2. `ix_line_snapshots_game_date`: Time-based filtering
3. `ix_line_snapshots_game_market_time`: Composite for latest snapshot queries
4. `ix_line_snapshots_splits`: RLM analysis queries

**Rationale**:
- Cover primary query patterns identified in requirements
- Game_id + timestamp composite supports "latest snapshot per game" queries
- Splits index supports RLM detection (tickets_pct, handle_pct comparisons)

#### 4. Validation Status Tracking

**Decision**: Include validation_status and validation_errors columns.

**Rationale**:
- Strict mode: Failed validation halts ingestion
- But we want to track what would have been rejected
- Future: Non-strict mode could store invalid data with status
- Supports audit trails and debugging

#### 5. American Odds Format

**Decision**: Store odds as `NUMERIC(10,2)` in American format (-110, +150).

**Rationale**:
- The Odds API returns American odds
- Preserves original data format
- Easy conversion to other formats if needed
- DECIMAL type prevents floating-point precision issues

## Consequences

### Positive

- Simple, performant schema for analytical workloads
- Supports all identified query patterns
- Easy to reason about and query
- Validation tracking enables quality monitoring

### Negative

- May need partitioning for very large datasets (millions of rows)
- Team name changes require data migration
- No referential integrity on game_id (external API identifier)

## Alternatives Considered

### Option A: Fully Normalized Schema

Separate tables: `games`, `teams`, `lines`, `splits`

- **Rejected**: Too complex for MVP, joins hurt dashboard performance

### Option B: Document Store (MongoDB)

Flexible schema for varying data sources.

- **Rejected**: PostgreSQL is team standard, relational queries needed for RLM

### Option C: Time-Series Database (TimescaleDB)

Hypertables for time-series optimization.

- **Rejected**: Overkill for current scale, adds complexity
- **Future**: Consider if >1M rows/day

## Implementation

- Migration: `migrations/versions/001_initial.py`
- Models: `src/database/models.py`
- Connection: `src/database/connection.py`

## References

- [line_snapshots_schema.md](../data/line_snapshots_schema.md)
- [database setup guide](../../setup/database.md)
