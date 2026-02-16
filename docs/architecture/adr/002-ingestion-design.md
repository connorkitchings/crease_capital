# Architecture Decision Record: Data Ingestion Design

**Status**: Accepted  
**Date**: 2026-02-16  
**Deciders**: Connor Kitchings (DataOps)  

## Context

Crease Capital needs to ingest NHL betting odds data from The Odds API. Key requirements:

1. Poll every 30 minutes for current odds
2. Handle rate limits (500 requests/month free tier)
3. Validate data before persistence (strict mode)
4. Support multiple data sources (future: splits data)
5. Reliable error handling and logging

## Decision

We will implement a **single-run script architecture** with the following design:

### Architecture Overview

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│   Cron/Prefect  │────▶│  ingest_odds.py  │────▶│  The Odds API   │
│   (Scheduler)   │     │   (CLI Script)   │     │   (Data Source) │
└─────────────────┘     └──────────────────┘     └─────────────────┘
                                │
                                ▼
                       ┌──────────────────┐
                       │    Validation    │
                       │   (Strict Mode)  │
                       └──────────────────┘
                                │
                                ▼
                       ┌──────────────────┐
                       │   PostgreSQL     │
                       │  line_snapshots  │
                       └──────────────────┘
```

### Key Design Decisions

#### 1. Single-Run Script vs. Long-Running Daemon

**Decision**: Implement `scripts/ingest_odds.py` as a single-run script.

**Implementation**:
```python
# Runs once and exits
python scripts/ingest_odds.py
```

**Rationale**:
- Simpler to reason about and debug
- Works natively with cron, Prefect, or other schedulers
- No process management complexity
- Clear success/failure exit codes
- Easier to test in isolation

**Trade-offs**:
- (+) Simplicity, reliability
- (+) Works with standard Unix tools
- (-) Higher latency (process startup time)
- (-) Connection overhead per run

#### 2. Strict Validation Mode

**Decision**: Halt ingestion on any validation failure.

**Implementation**:
```python
validate_snapshots(snapshots)  # Raises ValidationError on failure
```

**Exit Codes**:
- `0`: Success
- `1`: Validation failure
- `2`: API error
- `3`: Database error

**Rationale**:
- Data quality is critical for betting analytics
- Fail fast prevents bad data from polluting analysis
- Validation errors indicate upstream data issues
- Forces immediate attention to data problems

**Trade-offs**:
- (+) Ensures data quality
- (+) Catches API schema changes immediately
- (-) Pipeline stops if any record is invalid
- (-) Requires monitoring and alerting

**Future**: Non-strict mode could store invalid data with `validation_status='failed'` for later review.

#### 3. Synchronous HTTP Requests

**Decision**: Use synchronous `httpx` for API calls.

**Rationale**:
- Ingestion is I/O bound but sequential
- No need for async complexity at current scale
- Easier to debug and test
- Rate limiting makes concurrency unnecessary

**Trade-offs**:
- (+) Simpler code
- (+) Easier error handling
- (-) Not optimal for high-throughput scenarios

#### 4. Pydantic Models for Validation

**Decision**: Use Pydantic models for API response parsing and validation.

**Implementation**:
```python
class OddsAPIEvent(BaseModel):
    id: str
    sport_key: str
    commence_time: datetime
    home_team: str
    away_team: str
    bookmakers: List[OddsAPIBookmaker]
```

**Rationale**:
- Automatic type validation
- Clear data contracts
- Easy serialization/deserialization
- IDE support and documentation

#### 5. Idempotent Upserts

**Decision**: Design for idempotent writes using composite unique constraint.

**Constraint**:
```sql
UNIQUE(game_id, market_type, outcome_type, source, timestamp)
```

**Rationale**:
- Safe to re-run ingestion
- No duplicate data
- Supports backfills and replays
- Handles API retries safely

#### 6. Multi-Layer Validation

**Decision**: Validate at multiple stages:

1. **API Response Validation**: Pydantic models
2. **Business Logic Validation**: Custom validators module
3. **Database Constraints**: Schema-level validation

**Implementation**:
```python
# Stage 1: Pydantic parsing
event = OddsAPIEvent.model_validate(event_data)

# Stage 2: Business logic
validate_snapshots(snapshots)

# Stage 3: Database constraints
# Handled by SQLAlchemy and PostgreSQL
```

## Consequences

### Positive

- Simple, reliable ingestion pipeline
- Strong data quality guarantees
- Easy to operate and monitor
- Works with existing tools (cron, Prefect)

### Negative

- Strict mode requires robust alerting
- Single-run has overhead vs. daemon
- No built-in retry logic (relies on scheduler)

## Rate Limiting Strategy

**The Odds API Free Tier**:
- 500 requests/month
- NHL markets: ~48 requests/day (30-min polling)
- Monthly usage: ~1,440 requests

**Safety Measures**:
1. Poll only during active hours (optional enhancement)
2. Log remaining quota from API headers
3. Alert if approaching limit
4. Cache responses when possible

## Implementation

- Client: `src/ingestion/odds_api.py`
- Config: `src/ingestion/config.py`
- Validators: `src/ingestion/validators.py`
- CLI Script: `scripts/ingest_odds.py`

## References

- [The Odds API Documentation](https://the-odds-api.com/liveapi/guides/v4/)
- [validation.md](../data/validation.md)
- [API keys setup](../../setup/api_keys.md)
