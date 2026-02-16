# Session Log — 02-16-2026 (7 - Pilot Reliability Instrumentation)

## TL;DR
- **Goal**: Implement the pilot reliability plan (diagnostics, coverage visibility, and runbook updates).
- **Accomplished**: Added structured Covers scrape diagnostics, ingestion JSON reporting + match-rate guardrail, split coverage reporting script, tests, and docs/schedule updates.
- **Blockers**: Live Covers consensus remains unavailable during sampled run windows (8/8 pages no-consensus).
- **Next**: Run repeated pilot cycles and collect first non-empty split enrichment window for downstream signal metrics.
- **Branch**: `feat/crease-capital-bootstrap`

**Tags**: ["pilot", "ingestion", "covers", "coverage", "runbook", "week4"]

---

## Context
- **Started**: ~11:00
- **Ended**: ~11:10
- **Duration**: ~10 minutes
- **User Request**: "Implement the plan."
- **AI Tool**: Codex (GPT-5)

## Work Completed

### Files Modified
- `src/ingestion/covers_scraper.py`
  - Added `CoversScrapeDiagnostics` dataclass.
  - Added `get_game_splits_with_diagnostics()` to return splits + source/quality counters.
  - Instrumented fallback path with counts for no-consensus pages, parse failures, HTTP failures, and date skips.
- `scripts/ingest_splits.py`
  - Added `--report-json`, `--min-match-rate`, and `--unmatched-limit` flags.
  - Added structured JSON report output with parse + match metrics.
  - Added stdout diagnostics summary and coverage rates.
  - Extended dry-run behavior to compute matching/coverage (without writes).
- `scripts/report_split_coverage.py` (new)
  - Added coverage report for latest moneyline rows by game/outcome.
  - Supports text/JSON output and optional file export.
- `tests/ingestion/test_covers_scraper.py`
  - Added diagnostics tests for next-data source path and no-consensus fallback tracking.
- `tests/analysis/test_split_coverage_report.py` (new)
  - Added tests for latest-row selection and report coverage math.
- `README.md`
  - Added pilot diagnostics + coverage reporting commands.
- `docs/setup/splits_api_keys.md`
  - Added pilot reliability command set and corrected env var naming.
- `docs/runbook.md`
  - Added monitoring + troubleshooting for no-consensus and low coverage scenarios.
- `docs/implementation_schedule.md`
  - Updated Week 4/5 notes and changelog for reliability instrumentation.

### Commands Run
```bash
uv run ruff format src/ingestion/covers_scraper.py scripts/ingest_splits.py scripts/report_split_coverage.py tests/ingestion/test_covers_scraper.py tests/analysis/test_split_coverage_report.py
uv run ruff check src/ingestion/covers_scraper.py scripts/ingest_splits.py scripts/report_split_coverage.py tests/ingestion/test_covers_scraper.py tests/analysis/test_split_coverage_report.py
uv run pytest -q tests/ingestion/test_covers_scraper.py tests/analysis/test_split_coverage_report.py
uv run pytest -q  # fails in this env without optional extras
uv run --with fastapi --with nbformat --with nbconvert --with pydantic-settings --with httpx pytest -q
COVERS_RATE_LIMIT_SECONDS=0 uv run scripts/ingest_splits.py --dry-run --max-games 3 --report-json artifacts/splits_run_sample.json
uv run scripts/report_split_coverage.py --days 7 --output artifacts/split_coverage_sample.json
```

## Verification Results
- Ruff format/check: **pass**
- Targeted tests: **11 passed**
- Full test suite with required extras: **27 passed**
- Dry-run diagnostics sample:
  - source: `matchups_fallback`
  - matchups found: 8
  - consensus pages fetched: 8
  - no-consensus pages: 8
  - parsed splits: 0
- Coverage report sample: 0 latest rows in current 7-day window in local DB snapshot.

## Decisions Made
1. Keep strict non-dry behavior: fail when no snapshot rows are enriched.
2. Treat dry-run as full observability mode (including match rates) with no DB writes.
3. Add JSON report outputs to support repeated timestamped pilot reliability tracking.

## Next Steps
1. Execute repeated dry-runs at different windows and retain JSON outputs for trend analysis.
2. Run non-dry ingestion on first consensus-available window and measure `game_coverage_full_pct`.
3. Continue full pilot loop and capture first resolved backtest metrics (win rate/ROI).

## Handoff Notes
- New commands:
  - `uv run scripts/ingest_splits.py --dry-run --report-json <path>`
  - `uv run scripts/ingest_splits.py --min-match-rate 50`
  - `uv run scripts/report_split_coverage.py --days 7 --output <path>`
- External dependency risk persists: Covers consensus availability is time-window dependent.

---

**Session Owner**: Codex (GPT-5)
**User**: Connor
