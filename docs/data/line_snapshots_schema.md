# Line Snapshots Schema Reference

Complete reference for the `line_snapshots` table.

## Table Purpose

Stores historical snapshots of betting lines for NHL games, enabling:
- Time-series analysis of line movements
- Reverse Line Movement (RLM) detection
- Historical backtesting
- Real-time dashboard queries

## Schema

### Columns

| Column | Type | Nullable | Default | Description |
|--------|------|----------|---------|-------------|
| `id` | `INTEGER` | No | Auto-increment | Primary key |
| `game_id` | `VARCHAR(64)` | No | - | External API game identifier |
| `game_date` | `TIMESTAMP` | No | - | Scheduled game time |
| `home_team` | `VARCHAR(64)` | No | - | Home team name |
| `away_team` | `VARCHAR(64)` | No | - | Away team name |
| `market_type` | `VARCHAR(32)` | No | - | Type of bet (see below) |
| `outcome_type` | `VARCHAR(32)` | No | - | Which side (see below) |
| `current_line` | `NUMERIC(10,2)` | No | - | Current odds (American format) |
| `open_line` | `NUMERIC(10,2)` | Yes | NULL | Opening line if available |
| `tickets_pct` | `NUMERIC(5,2)` | Yes | NULL | % of public tickets (0-100) |
| `handle_pct` | `NUMERIC(5,2)` | Yes | NULL | % of money bet (0-100) |
| `source` | `VARCHAR(64)` | No | - | Data origin |
| `timestamp` | `TIMESTAMP` | No | - | When snapshot was taken |
| `created_at` | `TIMESTAMP` | No | `now()` | Record creation time |
| `updated_at` | `TIMESTAMP` | No | `now()` | Last modification |
| `validation_status` | `VARCHAR(32)` | No | `'pending'` | Validation state |
| `validation_errors` | `VARCHAR(1024)` | Yes | NULL | Error details |

### Market Types

| Value | Description | Example |
|-------|-------------|---------|
| `moneyline` | Win/lose bet | -110 |
| `puck_line` | Spread bet | +1.5 (-110) |
| `total` | Over/under | O 6.5 (-110) |

### Outcome Types

| Value | Description |
|-------|-------------|
| `home` | Home team win/cover |
| `away` | Away team win/cover |
| `over` | Total over |
| `under` | Total under |

### Sources

| Value | Description |
|-------|-------------|
| `odds_api` | The Odds API (primary) |
| `covers` | Covers.com (future) |
| `ev_analytics` | EV Analytics (future) |

### Validation Status

| Value | Description |
|-------|-------------|
| `pending` | Awaiting validation |
| `passed` | All checks passed |
| `failed` | Validation errors found |

## Constraints

### Primary Key
```sql
PRIMARY KEY (id)
```

### Unique Constraint
```sql
UNIQUE(game_id, market_type, outcome_type, source, timestamp)
```
Prevents duplicate snapshots from the same source at the same time.

### Indexes

```sql
-- Game lookups
INDEX ix_line_snapshots_game_id ON (game_id)

-- Date-based filtering
INDEX ix_line_snapshots_game_date ON (game_date)

-- Latest snapshot queries
INDEX ix_line_snapshots_game_market_time ON (game_id, market_type, timestamp)

-- RLM analysis
INDEX ix_line_snapshots_splits ON (tickets_pct, handle_pct, current_line)
```

## Common Queries

### Latest snapshot for a game
```sql
SELECT *
FROM line_snapshots
WHERE game_id = 'abc123'
ORDER BY timestamp DESC
LIMIT 1;
```

### All moneylines for today's games
```sql
SELECT *
FROM line_snapshots
WHERE market_type = 'moneyline'
  AND game_date::date = CURRENT_DATE
ORDER BY game_date, home_team;
```

### Reverse Line Movement candidates
```sql
SELECT *
FROM line_snapshots
WHERE tickets_pct < 40  -- Public fading
  AND handle_pct > 60   -- Money coming in
  AND market_type = 'moneyline'
ORDER BY timestamp DESC;
```

### Line movement for a game
```sql
SELECT timestamp, current_line, source
FROM line_snapshots
WHERE game_id = 'abc123'
  AND market_type = 'moneyline'
  AND outcome_type = 'home'
ORDER BY timestamp;
```

## Data Types

### American Odds Format

Stored as `NUMERIC(10,2)`:
- Negative values: Favorite (e.g., -110, -250)
- Positive values: Underdog (e.g., +150, +200)
- Never between -100 and +100 (exclusive)

Examples:
| Decimal | American | Meaning |
|---------|----------|---------|
| 1.91 | -110 | Bet $110 to win $100 |
| 2.50 | +150 | Bet $100 to win $150 |
| 1.40 | -250 | Bet $250 to win $100 |

### Percentages

Stored as `NUMERIC(5,2)` (0.00 to 100.00):
- `tickets_pct`: Distribution of bet count
- `handle_pct`: Distribution of money volume

Example: 35% tickets, 70% handle = public is fading but sharp money is in

## Performance Considerations

### Partitioning Strategy (Future)

If table grows beyond 10M rows, consider:
- Partition by `game_date` (monthly)
- Partition by `sport` (if multi-sport)

### Retention Policy (Future)

Consider archiving:
- Games older than 2 years to cold storage
- Keep aggregated statistics in main DB

## Related Tables (Future)

### games
Normalized game information (teams, scores, status)

### teams
Team metadata (abbreviations, conferences, ELO ratings)

### signals
Computed RLM signals and recommendations

## Migration History

| Version | Date | Change |
|---------|------|--------|
| 001_initial | 2026-02-16 | Initial table creation |
