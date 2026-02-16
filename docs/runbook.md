# Runbook

This runbook documents how to operate and troubleshoot the **Vibe Coding Data Science Template** in its default state. When the template becomes a named project, extend each section with environment-specific details per the [Template Kickoff Guide](./template_starting_guide.md).

## Table of Contents

- [Monitoring](#monitoring)
- [Common Issues & Troubleshooting](#common-issues--troubleshooting)
- [Deployment & Rollback](#deployment--rollback)
- [Contact & Escalation](#contact--escalation)

## Monitoring

- **CI Pipeline:** GitHub Actions workflow `.github/workflows/ci.yml` runs linting, security scans, and tests on every push/PR. Treat red builds as the primary health signal while the template is being tailored.
- **Prefect Flows (local):** When running `prefect server start`, use Prefect Orion UI (default `http://127.0.0.1:4200`) to inspect flow runs from `src/crease_capital/flows/`.
- **Structured Logs:** Application scripts use `crease_capital.utils.logging` which logs to stdout with timestamps and module names. Redirect output to files during longer runs for later analysis.
- **Splits Pilot Diagnostics:** Use `uv run scripts/ingest_splits.py --dry-run --report-json artifacts/splits_run.json` to capture per-run diagnostics (source path, no-consensus counts, match rates). Compare runs by timestamp to identify reliable ingestion windows.
- **Coverage Monitoring:** Use `uv run scripts/report_split_coverage.py --days 7 --output artifacts/split_coverage.json` to track split enrichment coverage for latest moneyline rows.

## Common Issues & Troubleshooting

### Issue: `uv sync` fails or dependencies missing

**Symptoms:**
- `uv sync` exits with resolution errors or missing interpreter messages.

**Troubleshooting Steps:**
1. Verify Python 3.11 is installed: `python3 --version`.
2. Clear the `.venv` (if created) and rerun `uv sync`.
3. On macOS/Linux, ensure `uv` binary is on the PATH (`which uv`).

**Resolution:**
Re-run `uv sync` after environment correction. Consult `pyproject.toml` to confirm dependency pins remain intact.

### Issue: Prefect example flow fails to start

**Symptoms:**
- CLI prints connection errors (e.g., `Failed to connect to Orion API`).

**Troubleshooting Steps:**
1. Ensure `prefect server start` is running in a separate terminal.
2. Export `PREFECT_API_URL=http://127.0.0.1:4200/api`.
3. Rerun `python src/crease_capital/flows/example_flow.py`.

**Resolution:**
Restart the Prefect server and flow once configuration variables are set. Document any persistent errors in `docs/knowledge_base.md`.

### Issue: CI pipeline red due to lint/test failure

**Symptoms:**
- GitHub Actions job fails on `ruff` or `pytest`.

**Troubleshooting Steps:**
1. Reproduce locally with `uv run ruff format . && uv run ruff check .` and `uv run pytest -vv`.
2. Apply fixes or update tests to meet expectations.
3. Push changes; confirm pipeline passes.

**Resolution:**
Keep local checks green before pushing to avoid repeated CI failures.

### Issue: Covers split ingest returns no records

**Symptoms:**
- `scripts/ingest_splits.py` prints `No split records parsed from Covers.`
- Diagnostics show `source=matchups_fallback` with high `no_consensus_pages`.

**Troubleshooting Steps:**
1. Run dry-run with diagnostics output:
   `uv run scripts/ingest_splits.py --dry-run --report-json artifacts/splits_run.json`
2. Confirm if consensus is unavailable (`no_consensus_pages > 0`) vs parser failure (`parse_failures > 0`).
3. Re-run at a later window (typically closer to game start) and compare diagnostics.

**Resolution:**
- If `no_consensus_pages` remains high across multiple windows, continue odds/results ingestion and treat splits as temporarily unavailable external dependency.
- If `parse_failures` rises, inspect `src/ingestion/covers_scraper.py` selectors and add regression tests.

### Issue: Splits parsed but enrichment coverage is low

**Symptoms:**
- `ingest_splits` reports low game match rate or many unmatched games.
- Coverage report shows low `game_coverage_full_pct`.

**Troubleshooting Steps:**
1. Generate coverage report:
   `uv run scripts/report_split_coverage.py --days 7`
2. Inspect unmatched game names in `ingest_splits` output for team alias mismatches.
3. Validate date alignment with `--date YYYY-MM-DD` when running ingest.

**Resolution:**
- Update team normalization mappings in `src/data/team_mappings.py`.
- Add parser/matching tests for newly observed aliases.
- Re-run dry-run first, then non-dry ingestion once match rates are acceptable.

## Deployment & Rollback

The template does not ship production deployments. When converting to a real project:

- Document deployment targets (staging/prod) and release commands here.
- Record rollback steps (e.g., revert tags, redeploy previous container).
- Link to automation scripts or external runbooks once created.

## Contact & Escalation

- **Primary Maintainer:** Connor Kitchings (`connorkitchings` on GitHub).
- **Escalation Path:** If adoption teams encounter issues beyond the template scope, open an issue in the repository and notify the DevEx Guild for triage.
