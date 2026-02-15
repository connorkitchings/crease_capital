# Crease Capital Vision

## Mission

Build a data-first NHL betting intelligence platform that captures market microstructure and surfaces high-conviction reverse line movement opportunities before they are obvious to the public.

## Core Thesis

The market edge comes from quantifying divergence between public participation and institutional conviction:

- Tickets percentage represents public betting volume (count of wagers).
- Handle percentage (money percentage) represents institutional confidence (size-weighted capital flow).
- Reverse line movement reveals when price action disagrees with public majority.

## Product Goals (v1)

- Maintain a reliable, timestamped history of NHL moneyline and puck line movement.
- Track ticket/handle splits from multiple providers.
- Trigger a deterministic RLM signal for candidate edges.
- Deliver simple ranked outputs suitable for manual and automated review.

## Non-Goals (v1)

- Automated bet execution.
- Correlated market arbitrage across books.
- Full player-prop modeling.

## Data Lifecycle

### 1. Ingestion

#### Odds feed

- Source: The Odds API.
- Polling cadence: every 30 minutes.
- Markets: NHL Moneyline and Puck Line.
- Snapshot payload minimum:
  - `captured_at_utc`
  - `game_id`
  - `commence_time_utc`
  - `bookmaker`
  - `market_type` (`moneyline` or `puck_line`)
  - `side` (home/away)
  - `price_american`
  - `line_value` (for puck line)

#### Splits feed

- Sources: Covers and EV Analytics (dual-source active mode).
- Ingestion rule:
  - Ingest both whenever available.
  - Store each source record independently with provenance.
- Canonical split selection for downstream signal evaluation:
  1. Most recent snapshot timestamp.
  2. Completeness (tickets + handle both present).
  3. Tie-breaker source priority: Covers, then EV Analytics.

### 2. Storage

Use PostgreSQL as the system of record.

#### Primary table: `line_snapshots`

Purpose: append-only ledger of every observed odds state and split context.

Suggested columns:

- `id` (bigserial primary key)
- `captured_at_utc` (timestamptz, indexed)
- `game_id` (text, indexed)
- `bookmaker` (text, indexed)
- `market_type` (text)
- `side` (text)
- `price_american` (integer)
- `line_value` (numeric, nullable)
- `tickets_pct` (numeric, nullable)
- `handle_pct` (numeric, nullable)
- `splits_source` (text, nullable)
- `odds_source` (text default `the_odds_api`)
- `ingestion_run_id` (uuid/text)

Recommended uniqueness strategy:

- Unique key on (`captured_at_utc`, `game_id`, `bookmaker`, `market_type`, `side`, `splits_source`) to avoid duplicate writes per capture cycle.

### 3. Signal Logic

#### Crease Signal (v1 definition)

Trigger fires when all conditions are true:

1. Team has `< 40%` of tickets.
2. Line moves in that team's favor by `>= 10` cents versus prior comparable snapshot.

Interpretation:

- Public participation is low (contrarian context).
- Market price improves anyway (possible sharp buy-side pressure).

Confidence weighting:

- Primary weight factor is `handle_pct` relative to `tickets_pct`.
- Higher handle concentration with depressed ticket share receives higher rank.

### 4. Serving and Consumption

- Analysis layer computes candidate signals every ingestion cycle.
- UI layer presents:
  - Active signals
  - Historical hit-rate slices
  - Source-quality diagnostics

## Data Quality and Reliability Standards

- All ingestion steps must be idempotent.
- Missing split data does not block odds ingestion.
- Source outages are logged with run-level status.
- Canonical source selection decisions are persisted for auditability.

## Immediate Build Target

This repository is considered bootstrap-ready when:

1. Environment variables are configured.
2. Docker image builds successfully.
3. Ingestion/database/analysis/ui scaffolding is in place.
4. Vision and signal definitions are fixed and versioned in this document.
