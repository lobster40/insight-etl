"""
ClickHouse state manager.

Provides state management and sync tracking using ClickHouse.
"""

import os
from datetime import datetime
from typing import Optional, Dict, Any, List

try:
    from clickhouse_driver import Client
    CLICKHOUSE_AVAILABLE = True
except ImportError:
    CLICKHOUSE_AVAILABLE = False


class ClickHouseStateManager:
    """ClickHouse-based state storage for production."""

    def __init__(
        self,
        host: str = None,
        port: int = None,
        database: str = None,
        user: str = None,
        password: str = None,
        init_usage_tables: bool = True
    ):
        if not CLICKHOUSE_AVAILABLE:
            raise ImportError("clickhouse-driver not installed. Run: uv pip install clickhouse-driver")

        # Get from env if not provided
        self.host = host or os.getenv('CLICKHOUSE_HOST', 'localhost')
        self.port = port or int(os.getenv('CLICKHOUSE_PORT', '9000'))
        self.database = database or os.getenv('CLICKHOUSE_DATABASE', 'analytics')
        self.user = user or os.getenv('CLICKHOUSE_USER', 'default')
        self.password = password or os.getenv('CLICKHOUSE_PASSWORD', '')
        self.table_prefix = os.getenv('TABLE_PREFIX', '')
        self.init_usage_tables = init_usage_tables

        # First, connect without database to ensure it exists
        temp_client = Client(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password
        )

        # Create database if it doesn't exist
        temp_client.execute(f'CREATE DATABASE IF NOT EXISTS {self.database}')
        temp_client.disconnect()

        # Now connect to the database
        self.client = Client(
            host=self.host,
            port=self.port,
            database=self.database,
            user=self.user,
            password=self.password
        )

        self._init_schema()

    def _table(self, name: str) -> str:
        """Get table name with optional prefix."""
        return f"{self.table_prefix}{name}" if self.table_prefix else name

    def _init_schema(self) -> None:
        """Initialize ClickHouse tables."""
        # Only create usage tables if explicitly requested (Claude ETL needs them, Windsurf doesn't)
        if not self.init_usage_tables:
            return

        # Sync state table
        self.client.execute(f"""
            CREATE TABLE IF NOT EXISTS {self._table('etl_sync_state')} (
                actor_type String,
                actor_key String,
                last_successful_date Nullable(String),
                cursor_token Nullable(String),
                updated_at DateTime,
                window_start Nullable(String),
                window_end Nullable(String)
            ) ENGINE = ReplacingMergeTree(updated_at)
            ORDER BY (actor_type, actor_key)
        """)

        # Sync runs table
        self.client.execute(f"""
            CREATE TABLE IF NOT EXISTS {self._table('etl_sync_runs')} (
                run_id String,
                actor_type Nullable(String),
                actor_key Nullable(String),
                window_start Nullable(String),
                window_end Nullable(String),
                status String,
                started_at DateTime,
                finished_at Nullable(DateTime),
                record_count Nullable(UInt32),
                page_count Nullable(UInt32),
                error_type Nullable(String)
            ) ENGINE = MergeTree()
            ORDER BY (started_at, run_id)
        """)

        # Usage metrics daily table
        self.client.execute(f"""
            CREATE TABLE IF NOT EXISTS {self._table('usage_metrics')} (
                date String,
                actor_type String,
                actor_key String,
                organization_id Nullable(String),
                customer_type Nullable(String),
                terminal_type String DEFAULT '',
                num_sessions UInt32 DEFAULT 0,
                loc_added UInt32 DEFAULT 0,
                loc_removed UInt32 DEFAULT 0,
                commits_by_claude_code UInt32 DEFAULT 0,
                pull_requests_by_claude_code UInt32 DEFAULT 0,
                edit_tool_accepted UInt32 DEFAULT 0,
                edit_tool_rejected UInt32 DEFAULT 0,
                multi_edit_tool_accepted UInt32 DEFAULT 0,
                multi_edit_tool_rejected UInt32 DEFAULT 0,
                write_tool_accepted UInt32 DEFAULT 0,
                write_tool_rejected UInt32 DEFAULT 0,
                notebook_edit_tool_accepted UInt32 DEFAULT 0,
                notebook_edit_tool_rejected UInt32 DEFAULT 0
            ) ENGINE = ReplacingMergeTree()
            ORDER BY (date, actor_type, actor_key, terminal_type)
        """)

        # Usage model breakdown table
        self.client.execute(f"""
            CREATE TABLE IF NOT EXISTS {self._table('model_breakdown')} (
                date String,
                actor_type String,
                actor_key String,
                model String,
                tokens_input UInt32 DEFAULT 0,
                tokens_output UInt32 DEFAULT 0,
                tokens_cache_read UInt32 DEFAULT 0,
                tokens_cache_creation UInt32 DEFAULT 0,
                estimated_cost_cents UInt32 DEFAULT 0,
                estimated_cost_currency String DEFAULT 'USD'
            ) ENGINE = ReplacingMergeTree()
            ORDER BY (date, actor_type, actor_key, model)
        """)

    def get_last_synced_date(self, actor_type: str, actor_key: str) -> Optional[str]:
        """Get last successfully synced date for actor."""
        result = self.client.execute(f"""
            SELECT last_successful_date
            FROM {self._table('etl_sync_state')}
            WHERE actor_type = %(actor_type)s AND actor_key = %(actor_key)s
            ORDER BY updated_at DESC
            LIMIT 1
            """,
            {'actor_type': actor_type, 'actor_key': actor_key}
        )
        return result[0][0] if result else None

    def update_state(
        self,
        actor_type: str,
        actor_key: str,
        last_successful_date: str,
        cursor_token: Optional[str] = None,
        window_start: Optional[str] = None,
        window_end: Optional[str] = None
    ) -> None:
        """Update sync state for actor."""
        self.client.execute(f"""
            INSERT INTO {self._table('etl_sync_state')}
                (actor_type, actor_key, last_successful_date, cursor_token,
                 updated_at, window_start, window_end)
            VALUES
            """,
            [{
                'actor_type': actor_type,
                'actor_key': actor_key,
                'last_successful_date': last_successful_date,
                'cursor_token': cursor_token,
                'updated_at': datetime.now(),
                'window_start': window_start,
                'window_end': window_end
            }]
        )

    def record_sync_run(self, run_data: Dict[str, Any]) -> None:
        """Record sync run metadata."""
        self.client.execute(f"""
            INSERT INTO {self._table('etl_sync_runs')}
                (run_id, actor_type, actor_key, window_start, window_end,
                 status, started_at, finished_at, record_count, page_count, error_type)
            VALUES
            """,
            [{
                'run_id': run_data['run_id'],
                'actor_type': run_data.get('actor_type'),
                'actor_key': run_data.get('actor_key'),
                'window_start': run_data.get('window_start'),
                'window_end': run_data.get('window_end'),
                'status': run_data['status'],
                'started_at': datetime.fromisoformat(run_data.get('started_at', datetime.now().isoformat())),
                'finished_at': datetime.fromisoformat(run_data['finished_at']) if run_data.get('finished_at') else None,
                'record_count': run_data.get('record_count'),
                'page_count': run_data.get('page_count'),
                'error_type': run_data.get('error_type')
            }]
        )

    def save_usage_metrics(self, record: Dict[str, Any]) -> None:
        """Insert or update daily usage metrics record."""
        self.client.execute(f"""
            INSERT INTO {self._table('usage_metrics')}
                (date, actor_type, actor_key, organization_id, customer_type,
                 terminal_type, num_sessions, loc_added, loc_removed,
                 commits_by_claude_code, pull_requests_by_claude_code,
                 edit_tool_accepted, edit_tool_rejected,
                 multi_edit_tool_accepted, multi_edit_tool_rejected,
                 write_tool_accepted, write_tool_rejected,
                 notebook_edit_tool_accepted, notebook_edit_tool_rejected)
            VALUES
            """,
            [{
                'date': record['date'],
                'actor_type': record['actor_type'],
                'actor_key': record['actor_key'],
                'organization_id': record.get('organization_id'),
                'customer_type': record.get('customer_type'),
                'terminal_type': record.get('terminal_type') or '',
                'num_sessions': record.get('num_sessions', 0),
                'loc_added': record.get('loc_added', 0),
                'loc_removed': record.get('loc_removed', 0),
                'commits_by_claude_code': record.get('commits_by_claude_code', 0),
                'pull_requests_by_claude_code': record.get('pull_requests_by_claude_code', 0),
                'edit_tool_accepted': record.get('edit_tool_accepted', 0),
                'edit_tool_rejected': record.get('edit_tool_rejected', 0),
                'multi_edit_tool_accepted': record.get('multi_edit_tool_accepted', 0),
                'multi_edit_tool_rejected': record.get('multi_edit_tool_rejected', 0),
                'write_tool_accepted': record.get('write_tool_accepted', 0),
                'write_tool_rejected': record.get('write_tool_rejected', 0),
                'notebook_edit_tool_accepted': record.get('notebook_edit_tool_accepted', 0),
                'notebook_edit_tool_rejected': record.get('notebook_edit_tool_rejected', 0)
            }]
        )

    def save_model_breakdown(self, record: Dict[str, Any]) -> None:
        """Insert or update model breakdown record."""
        self.client.execute(f"""
            INSERT INTO {self._table('model_breakdown')}
                (date, actor_type, actor_key, model, tokens_input, tokens_output,
                 tokens_cache_read, tokens_cache_creation,
                 estimated_cost_cents, estimated_cost_currency)
            VALUES
            """,
            [{
                'date': record['date'],
                'actor_type': record['actor_type'],
                'actor_key': record['actor_key'],
                'model': record['model'],
                'tokens_input': record.get('tokens_input', 0),
                'tokens_output': record.get('tokens_output', 0),
                'tokens_cache_read': record.get('tokens_cache_read', 0),
                'tokens_cache_creation': record.get('tokens_cache_creation', 0),
                'estimated_cost_cents': record.get('estimated_cost_cents', 0),
                'estimated_cost_currency': record.get('estimated_cost_currency', 'USD')
            }]
        )

    def _aggregate_metrics(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Aggregate metrics records by (date, actor_type, actor_key), summing numeric fields."""
        aggregated: Dict[tuple, Dict[str, Any]] = {}
        numeric_fields = [
            'num_sessions', 'loc_added', 'loc_removed', 'commits_by_claude_code',
            'pull_requests_by_claude_code', 'edit_tool_accepted', 'edit_tool_rejected',
            'multi_edit_tool_accepted', 'multi_edit_tool_rejected',
            'write_tool_accepted', 'write_tool_rejected',
            'notebook_edit_tool_accepted', 'notebook_edit_tool_rejected',
        ]
        for r in records:
            key = (r['date'], r['actor_type'], r['actor_key'], r.get('terminal_type') or '')
            if key not in aggregated:
                aggregated[key] = dict(r)
            else:
                for f in numeric_fields:
                    aggregated[key][f] = aggregated[key].get(f, 0) + r.get(f, 0)
        return list(aggregated.values())

    def _aggregate_model_breakdown(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Aggregate model breakdown records by (date, actor_type, actor_key, model), summing numeric fields."""
        aggregated: Dict[tuple, Dict[str, Any]] = {}
        numeric_fields = [
            'tokens_input', 'tokens_output', 'tokens_cache_read',
            'tokens_cache_creation', 'estimated_cost_cents',
        ]
        for r in records:
            key = (r['date'], r['actor_type'], r['actor_key'], r['model'])
            if key not in aggregated:
                aggregated[key] = dict(r)
            else:
                for f in numeric_fields:
                    aggregated[key][f] = aggregated[key].get(f, 0) + r.get(f, 0)
        return list(aggregated.values())

    def save_usage_batch(self, metrics_records: List[Dict[str, Any]], model_breakdown_records: List[Dict[str, Any]]) -> None:
        """Save batch of usage metrics and model breakdowns."""
        metrics_records = self._aggregate_metrics(metrics_records)
        model_breakdown_records = self._aggregate_model_breakdown(model_breakdown_records)

        if metrics_records:
            self.client.execute(f"""
                INSERT INTO {self._table('usage_metrics')}
                    (date, actor_type, actor_key, organization_id, customer_type,
                     terminal_type, num_sessions, loc_added, loc_removed,
                     commits_by_claude_code, pull_requests_by_claude_code,
                     edit_tool_accepted, edit_tool_rejected,
                     multi_edit_tool_accepted, multi_edit_tool_rejected,
                     write_tool_accepted, write_tool_rejected,
                     notebook_edit_tool_accepted, notebook_edit_tool_rejected)
                VALUES
                """,
                [
                    {
                        'date': r['date'],
                        'actor_type': r['actor_type'],
                        'actor_key': r['actor_key'],
                        'organization_id': r.get('organization_id'),
                        'customer_type': r.get('customer_type'),
                        'terminal_type': r.get('terminal_type') or '',
                        'num_sessions': r.get('num_sessions', 0),
                        'loc_added': r.get('loc_added', 0),
                        'loc_removed': r.get('loc_removed', 0),
                        'commits_by_claude_code': r.get('commits_by_claude_code', 0),
                        'pull_requests_by_claude_code': r.get('pull_requests_by_claude_code', 0),
                        'edit_tool_accepted': r.get('edit_tool_accepted', 0),
                        'edit_tool_rejected': r.get('edit_tool_rejected', 0),
                        'multi_edit_tool_accepted': r.get('multi_edit_tool_accepted', 0),
                        'multi_edit_tool_rejected': r.get('multi_edit_tool_rejected', 0),
                        'write_tool_accepted': r.get('write_tool_accepted', 0),
                        'write_tool_rejected': r.get('write_tool_rejected', 0),
                        'notebook_edit_tool_accepted': r.get('notebook_edit_tool_accepted', 0),
                        'notebook_edit_tool_rejected': r.get('notebook_edit_tool_rejected', 0)
                    }
                    for r in metrics_records
                ]
            )

        if model_breakdown_records:
            self.client.execute(f"""
                INSERT INTO {self._table('model_breakdown')}
                    (date, actor_type, actor_key, model, tokens_input, tokens_output,
                     tokens_cache_read, tokens_cache_creation,
                     estimated_cost_cents, estimated_cost_currency)
                VALUES
                """,
                [
                    {
                        'date': r['date'],
                        'actor_type': r['actor_type'],
                        'actor_key': r['actor_key'],
                        'model': r['model'],
                        'tokens_input': r.get('tokens_input', 0),
                        'tokens_output': r.get('tokens_output', 0),
                        'tokens_cache_read': r.get('tokens_cache_read', 0),
                        'tokens_cache_creation': r.get('tokens_cache_creation', 0),
                        'estimated_cost_cents': r.get('estimated_cost_cents', 0),
                        'estimated_cost_currency': r.get('estimated_cost_currency', 'USD')
                    }
                    for r in model_breakdown_records
                ]
            )

    def close(self):
        """Close ClickHouse connection."""
        self.client.disconnect()
