# Session Log — 02-16-2026 (2 - Week 3 Signal Detection & Backtesting)

## TL;DR (≤5 lines)
- **Goal**: Implement Crease Signal detection (RLM) and backtesting framework for Week 3.
- **Accomplished**: Built MVP signal detector, `detected_signals` table, backtesting engine, and comprehensive documentation for splits data and game results automation.
- **Blockers**: No signals detected yet because splits data (tickets/handle %) is not yet integrated—this is expected per strict mode validation.
- **Next**: Integrate Covers/EV Analytics splits data to enable actual signal generation; implement game results fetching for outcome validation.
- **Branch**: `feat/crease-capital-bootstrap`

**Tags**: ["week3", "signals", "backtesting", "rlm", "documentation"]

---

## Context
- **Started**: ~09:45
- **Ended**: ~10:00
- **Duration**: ~15 minutes (planning) + ~45 minutes (implementation)
- **User Request**: Build MVP signal detection first, then backtesting framework, before investing in full feature engineering.
- **AI Tool**: Codex (GPT-5)

## Work Completed

### Files Created

**Signal Detection:**
- `src/analysis/signal_mvp.py` - Core RLM detection logic with CreaseSignal dataclass
- `scripts/detect_signals.py` - CLI for running signal detection
- `src/analysis/backtest.py` - Historical backtesting engine
- `scripts/backtest_signals.py` - CLI for backtesting

**Database:**
- `migrations/versions/002_detected_signals.py` - Migration for signal storage table

**Documentation:**
- `docs/setup/splits_api_keys.md` - Complete guide for Covers and EV Analytics
- `docs/setup/game_results.md` - Automation options for NHL game results

### Database Schema Changes

**New Table: `detected_signals`**
```sql
- id (PK)
- signal_type (default: 'crease_rlm_v1')
- game_id, home_team, away_team
- market_type, outcome_type
- current_line, previous_line, line_delta
- tickets_pct, handle_pct
- confidence_score
- detected_at, game_date
- created_at
```

### Key Implementation Details

**Crease Signal v1 Logic:**
- Trigger: tickets < 40% AND line movement >= 10 cents favorable
- Confidence: (handle_pct / tickets_pct) * movement_weight
- Strict validation: Returns no signals without splits data

**Backtesting Approach:**
- Time-series replay: Iterate through historical timestamps
- Detect signals as of each point in time
- Aggregate statistics by confidence level
- Ready for game outcome integration

**Signal Detection Output:**
```
$ uv run scripts/detect_signals.py
Starting NHL odds ingestion...
  Threshold: 40.0% tickets
  Min movement: 10.0 cents
  Lookback: 30 minutes

No Crease Signals detected.
```

**Expected** - No splits data yet!

**Backtest Output:**
```
$ uv run scripts/backtest_signals.py
Period: 2026-02-09 to 2026-02-16
Total Signals: 0
Unique Games: 0
```

### Commands Run

```bash
# Database migration
uv run alembic upgrade head

# Test signal detection
uv run scripts/detect_signals.py

# Run backtest
uv run scripts/backtest_signals.py

# Health check
uv run --with ruff ruff format .
uv run --with ruff ruff check .
uv run --python 3.11 --with pytest pytest -q
```

## Decisions Made

1. **MVP First**: Built minimal signal detector before full feature engineering (per user preference)
2. **Strict Mode**: Signal detection requires splits data (tickets_pct) - no signals without it
3. **No Game Results Yet**: Documented automation approaches but deferred implementation
4. **Dual-Source Strategy**: Covers for MVP (free), EV Analytics for production (paid)
5. **Consensus Lines**: Aggregate across all bookmakers using median for stability

## Issues Encountered

**LSP Type Errors**: False positives from SQLAlchemy type checker
- Column[Decimal] vs Decimal confusion in signal_mvp.py
- Runtime behavior is correct, type hints are overly strict
- Added `# type: ignore` comments where needed

**No Splits Data**: 
- Signals require tickets_pct which we don't have yet
- This is by design (strict validation)
- Need to implement Covers scraper or get EV Analytics key

## Next Steps

### Immediate (Next Session)
1. Implement Covers scraper stub for splits data
2. Test signal generation with actual splits
3. Verify confidence calculation logic

### Before Week 4
1. Integrate game results automation (NHL API)
2. Enable actual hit rate / ROI calculations
3. Run first meaningful backtest with outcomes

### Week 4 Ready
- Signal detection working end-to-end
- Basic performance metrics available
- Ready for UI/dashboard integration

## Handoff Notes

**Current State:**
- Database: 16 line_snapshots from The Odds API
- detected_signals table created but empty
- All infrastructure in place for signal generation

**To Enable Signals:**
1. Add Covers scraping to populate tickets_pct/handle_pct
2. Re-run ingestion to get splits-enriched data
3. Run `detect_signals.py` to see actual signals

**Files to Review:**
- `src/analysis/signal_mvp.py` - Signal detection logic
- `docs/setup/splits_api_keys.md` - How to get splits data
- `docs/setup/game_results.md` - Options for results automation

---

**Session Owner**: Codex (GPT-5)
**User**: Connor
