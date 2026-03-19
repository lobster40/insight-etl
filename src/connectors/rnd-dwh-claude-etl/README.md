# Claude Analytics ETL

ETL for collecting Claude Code Analytics metrics with new architecture.

## Architecture

**Composition-based** - independent components:

```
ClaudeAnalyticsProvider (30 строк)
    ↓ uses
UniversalHTTPClient
    ↓ composition
┌──────────────┬───────────────┬──────────────────┐
│ APIKeyAuth   │ RetryExecutor │ CursorPagination │
└──────────────┴───────────────┴──────────────────┘
```

**State management:**
- Dev: SQLite (простой, локальный)
- Prod: ClickHouse (shared, scalable)

## Quick Start

### 1. Setup

```bash
cd new_etl/rnd-dwh-claude-etl

# Create .env
cp .env.example .env

# Edit .env and add your CLAUDE_ADMIN_API_KEY
```

### 2. Install (uv)

```bash
# Install uv if needed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv pip install -r requirements.txt
```

### 3. Run

**Development (SQLite):**
```bash
# Full sync
python -m etl.cli sync --start-date 2026-01-01

# Incremental sync (from last synced date)
python -m etl.cli sync --incremental
```

**Production (ClickHouse):**
```bash
# Set ENV=production in .env or export
export ENV=production
export CLICKHOUSE_HOST=your-clickhouse-host
export CLICKHOUSE_DATABASE=analytics

# Run sync
python -m etl.cli sync --incremental
```

## Configuration

Env vars (see `.env.example`):

- `CLAUDE_ADMIN_API_KEY` - Claude Admin API key (required)
- `ENV` - environment: `development` (SQLite) | `production` (ClickHouse)

**Debug Cache (offline debugging):**
- `ETL_DEBUG_MODE` - Enable raw API response caching (default: 0)
- `ETL_CACHE_DIR` - Cache directory (default: ./cache)

**ClickHouse settings (production only):**
- `CLICKHOUSE_HOST` - ClickHouse host (default: localhost)
- `CLICKHOUSE_PORT` - ClickHouse port (default: 9000)
- `CLICKHOUSE_DATABASE` - Database name (default: analytics)
- `CLICKHOUSE_USER` - User (default: default)
- `CLICKHOUSE_PASSWORD` - Password (default: empty)

## Debug Cache - Offline Debugging

When ETL fails or you need to debug data transformation, you don't want to hit the API repeatedly.
**Debug Cache** saves raw HTTP responses from the provider to JSON files.

### Usage

**1. Enable cache and download data:**
```bash
# In .env or export
export ETL_DEBUG_MODE=1

# Run sync - data will be cached
python -m etl.cli sync --start-date 2026-02-01

# Cache is saved to ./cache/claude/
```

**2. Offline debugging - data comes from cache:**
```bash
# Run sync again - data comes from cache, API is not called
python -m etl.cli sync --start-date 2026-02-01

# Logs will show: ✅ Cache HIT: 20260216_143022_200.json
```

**3. Cache management:**
```bash
# View cached requests
python -m etl.cli cache list

# Clear cache (with confirmation)
python -m etl.cli cache clear --confirm
```

### How it works

```
UniversalHTTPClient
    ↓ GET request?
    ├── Cache HIT → return cached response
    └── Cache MISS →
          ├── Make HTTP request to API
          ├── Save to cache/{provider}/{hash}/{timestamp}_{status}.json
          └── Return response
```

Cache works **in both CLI and Dagster** - env variables work in both modes.

**Cache structure:**
```
cache/
└── claude/
    └── a3f2e1b4/  # hash of (method + url + params)
        ├── 20260216_143022_200.json  # timestamp_status
        └── 20260216_153011_200.json
```

**When cache is useful:**
- Debugging data normalization (no need to re-download data)
- ETL pipeline errors (can re-run without hitting API)
- Developing exporters (Singer, etc)
- Testing transformations

## Data Flow

```
Claude API
    ↓ fetch (Provider: auth + retry + pagination)
Raw API Records
    ↓ normalize (Normalizer: API → DB schema)
Normalized Records (metrics + model_breakdown)
    ↓ save
SQLite (dev) / ClickHouse (prod)
    ├── usage_metrics_daily      # LOC, sessions, commits, tool actions
    └── usage_model_breakdown    # Tokens, cost by model
```

## State Management

**Development (SQLite):**
```
data/claude_analytics.db
├── sync_state              # Last synced dates
├── sync_runs               # Audit trail
├── usage_metrics_daily     # Metrics data (LOC, sessions, commits, tools)
└── usage_model_breakdown   # Token/cost by model
```

**Production (ClickHouse):**
```sql
analytics.etl_sync_state            # ReplacingMergeTree
analytics.etl_sync_runs             # MergeTree
analytics.usage_metrics_daily       # ReplacingMergeTree
analytics.usage_model_breakdown     # ReplacingMergeTree
```

**Switching storage:**
- Set `ENV=development` → SQLite (data/claude_analytics.db)
- Set `ENV=production` → ClickHouse (auto-creates tables)

## API Details

- **Endpoint:** `https://api.anthropic.com/v1/organizations/usage_report/claude_code`
- **Auth:** x-api-key header
- **Pagination:** Cursor-based (page token)
- **Response:**
  ```json
  {
    "data": [{
      "date": "2026-01-01",
      "actor": {"type": "user_actor", "email_address": "user@example.com"},
      "core_metrics": {
        "num_sessions": 10,
        "lines_of_code": {"added": 500, "removed": 200},
        "commits_by_claude_code": 5,
        "pull_requests_by_claude_code": 2
      },
      "tool_actions": {
        "edit_tool": {"accepted": 20, "rejected": 3},
        "write_tool": {"accepted": 10, "rejected": 1}
      },
      "model_breakdown": [{
        "model": "claude-sonnet-4.5",
        "tokens": {"input": 10000, "output": 5000},
        "estimated_cost": {"amount": 150, "currency": "USD"}
      }]
    }],
    "has_more": true,
    "next_page": "cursor_token"
  }
  ```

## Field Mapping

**API Response → usage_metrics_daily:**
- `date` → `date`
- `actor.type` → `actor_type`
- `actor.email_address` / `actor.api_key_name` → `actor_key`
- `core_metrics.num_sessions` → `num_sessions`
- `core_metrics.lines_of_code.{added,removed}` → `loc_{added,removed}`
- `core_metrics.commits_by_claude_code` → `commits_by_claude_code`
- `tool_actions.{tool}.{accepted,rejected}` → `{tool}_{accepted,rejected}`

**API Response → usage_model_breakdown:**
- `model_breakdown[].model` → `model`
- `model_breakdown[].tokens.{input,output,cache_read,cache_creation}` → `tokens_{...}`
- `model_breakdown[].estimated_cost.amount` → `estimated_cost_cents`

## Custom Retry (провайдер-specific)

Если нужен custom retry для Claude:

```python
# etl/custom_retry.py
from core.client.components.retry import RetryStrategy

class ClaudeRetry(RetryStrategy):
    def get_wait_time(self, attempt: int, exception: Exception) -> float:
        # Custom logic
        return min(3.0 ** attempt, 120.0)

# provider.py
retry = RetryExecutor(strategy=ClaudeRetry())
client = UniversalHTTPClient(..., retry_executor=retry)
```

## Docker

```bash
# Build
docker build -t claude-etl .

# Run
docker run --env-file .env claude-etl sync --incremental
```

## Jenkins

См. `Jenkinsfile` - credentials настроены в Jenkins Credentials Plugin.

```groovy
environment {
    CLAUDE_ADMIN_API_KEY = credentials('claude-admin-api-key')
}
```

## Next Steps

- [x] ~~Add data normalization~~ ✅ Done
- [x] ~~Add SQLite storage для dev~~ ✅ Done
- [x] ~~Add ClickHouse storage для prod~~ ✅ Done
- [ ] Add Singer export support (optional)
- [ ] Port Copilot ETL to new architecture
- [ ] Port Windsurf ETL to new architecture

## Reference

- Старая версия: `/Users/abobrov/ETL-research/rnd-dwh-claude-etl/`
- Core components: `../core/`
- Implementation plan: `../../IMPLEMENTATION_PLAN.md`
