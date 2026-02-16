# Crease Capital: Sharp NHL Market Intelligence

Crease Capital is an NHL betting analytics platform focused on detecting market inefficiencies from line movement and betting splits.

## Core Thesis

"Identifying Reverse Line Movement (RLM) by quantifying the divergence between public betting volume (Tickets) and institutional volume (Handle) in the NHL crease."

Public ticket count often captures consensus narrative. Handle concentration captures conviction. When the line moves against public positioning, we treat that as a potential signal of sharp influence.

## Platform Goals

- Track NHL moneyline and puck line movement in near real time.
- Capture ticket-vs-handle divergence from multiple split sources.
- Detect actionable RLM setups with explicit, testable thresholds.
- Expose ranked signals in a Streamlit dashboard for rapid decisioning.

## High-Level Architecture

1. Ingestion (`src/ingestion`)
- Poll The Odds API every 30 minutes for NHL markets.
- Collect split snapshots from Covers and EV Analytics.

2. Storage (`src/database`)
- Persist every observed price state in Postgres table `line_snapshots`.
- Preserve source and timestamp provenance for replay and backtests.

3. Analysis (`src/analysis`)
- Compute line deltas, market drift, and RLM events.
- Generate Crease Signal and confidence rankings.
- Host ELO-based team strength context for filtering.

4. UI (`src/ui`)
- Streamlit dashboard for signal monitoring and drill-down.

## Repository Layout

```text
crease_capital/
├── src/
│   ├── crease_capital/   # Existing Python package
│   ├── ingestion/        # Odds/splits clients and scrapers
│   ├── database/         # Postgres connections and migrations
│   ├── analysis/         # RLM and ELO logic
│   └── ui/               # Streamlit components
├── vision.md             # Product and data lifecycle specification
├── .env.example          # Required environment variables
└── Dockerfile            # First container build target
```

## Quickstart

```bash
uv sync
cp .env.example .env
uv run pytest
```

## Signal Validation Flow (Pilot)

Run these in sequence for an end-to-end validation cycle:

```bash
# 1) Pull current odds and store line snapshots
uv run scripts/ingest_odds.py

# 2) Enrich latest snapshots with Covers ticket/handle splits
uv run scripts/ingest_splits.py

# Optional: emit structured ingestion diagnostics for pilot tracking
uv run scripts/ingest_splits.py --dry-run --report-json artifacts/splits_run.json

# 3) Detect candidate RLM signals
uv run scripts/detect_signals.py

# 4) Fetch game results (daily after games finish)
uv run scripts/fetch_results.py --days 7 --finished-only

# 5) Evaluate win rate and ROI for resolved signals
uv run scripts/backtest_signals.py --days 28

# Optional: quantify split enrichment coverage on latest rows
uv run scripts/report_split_coverage.py --days 7
```

## Environment Variables

Populate the following in `.env`:

- `ODDS_API_KEY`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `COVERS_ENABLED`
- `COVERS_RATE_LIMIT_SECONDS`
- `COVERS_TIMEOUT`

## First Docker Build

```bash
docker build -t crease_capital:bootstrap .
```

If the build succeeds, the project is scaffolded and ready for ingestion and signal implementation.
