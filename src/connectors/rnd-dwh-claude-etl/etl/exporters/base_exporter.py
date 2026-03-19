"""
Base exporter for Claude Analytics data (ClickHouse only).

Handles database access and data fetching for all tables.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class BaseExporter:
    """
    Base exporter for Claude Analytics tables (ClickHouse only).

    Handles:
    - Database access via state manager
    - Incremental export logic
    - State management
    """

    def __init__(self, state_manager, state: Optional[Dict[str, Any]] = None):
        """
        Initialize base exporter.

        Args:
            state_manager: ClaudeStateExtensions instance (with ClickHouse)
            state: Optional state dict with table-specific last_exported_date
        """
        self.state_manager = state_manager
        self.state = state or {}

    def get_state(self) -> Dict[str, Any]:
        """Get current state."""
        return self.state

    def update_state(self, **kwargs):
        """Update state."""
        self.state.update(kwargs)

    def get_yesterday_date(self) -> str:
        """Get yesterday's date (YYYY-MM-DD)."""
        yesterday = datetime.now() - timedelta(days=1)
        return yesterday.strftime('%Y-%m-%d')

    def _table(self, name: str) -> str:
        """Get table name with prefix."""
        return self.state_manager._table(name)

    # ========== USAGE METRICS DAILY TABLE ==========

    def fetch_usage_metrics_daily(self) -> List[Dict[str, Any]]:
        """
        Fetch usage_metrics_daily incrementally from ClickHouse.

        - If state has 'usage_metrics_daily.last_exported_date', fetches from that date (exclusive) to yesterday (inclusive)
        - If no state, fetches all data up to yesterday (inclusive)
        - Never includes current day (it's mutable)

        Returns:
            List of metric dictionaries
        """
        yesterday = self.get_yesterday_date()
        metrics_state = self.state.get('usage_metrics_daily', {})
        last_exported_date = metrics_state.get('last_exported_date')

        # Build query
        if last_exported_date:
            logger.info(f"Incremental export: from {last_exported_date} (exclusive) to {yesterday} (inclusive)")
            where_clause = f"WHERE date > '{last_exported_date}' AND date <= '{yesterday}'"
        else:
            logger.info(f"Full export: all data up to {yesterday} (inclusive)")
            where_clause = f"WHERE date <= '{yesterday}'"

        query = f"""
            SELECT date, actor_type, actor_key, organization_id, customer_type, terminal_type,
                   num_sessions, loc_added, loc_removed, commits_by_claude_code,
                   pull_requests_by_claude_code, edit_tool_accepted, edit_tool_rejected,
                   multi_edit_tool_accepted, multi_edit_tool_rejected, write_tool_accepted,
                   write_tool_rejected, notebook_edit_tool_accepted, notebook_edit_tool_rejected
            FROM {self._table('usage_metrics')}
            FINAL
            {where_clause}
            ORDER BY date, actor_key
        """

        rows = self.state_manager.base_manager.client.execute(query)

        metrics = [{
            'date': row[0],
            'actor_type': row[1],
            'actor_key': row[2],
            'organization_id': row[3],
            'customer_type': row[4],
            'terminal_type': row[5],
            'num_sessions': row[6],
            'loc_added': row[7],
            'loc_removed': row[8],
            'commits_by_claude_code': row[9],
            'pull_requests_by_claude_code': row[10],
            'edit_tool_accepted': row[11],
            'edit_tool_rejected': row[12],
            'multi_edit_tool_accepted': row[13],
            'multi_edit_tool_rejected': row[14],
            'write_tool_accepted': row[15],
            'write_tool_rejected': row[16],
            'notebook_edit_tool_accepted': row[17],
            'notebook_edit_tool_rejected': row[18]
        } for row in rows]

        logger.info(f"Fetched {len(metrics)} usage_metrics_daily")

        # Update state
        if 'usage_metrics_daily' not in self.state:
            self.state['usage_metrics_daily'] = {}

        if metrics:
            max_exported_date = max(m['date'] if isinstance(m['date'], str) else m['date'].strftime('%Y-%m-%d') for m in metrics)
            self.state['usage_metrics_daily']['last_exported_date'] = max_exported_date
            logger.info(f"State updated: usage_metrics_daily.last_exported_date = {max_exported_date}")

        return metrics

    # ========== USAGE MODEL BREAKDOWN TABLE ==========

    def fetch_usage_model_breakdown(self) -> List[Dict[str, Any]]:
        """
        Fetch usage_model_breakdown incrementally from ClickHouse.

        Returns:
            List of model breakdown dictionaries
        """
        yesterday = self.get_yesterday_date()
        state_key = 'usage_model_breakdown'
        table_state = self.state.get(state_key, {})
        last_exported_date = table_state.get('last_exported_date')

        # Build query
        if last_exported_date:
            where_clause = f"WHERE date > '{last_exported_date}' AND date <= '{yesterday}'"
        else:
            where_clause = f"WHERE date <= '{yesterday}'"

        query = f"""
            SELECT date, actor_type, actor_key, model, tokens_input, tokens_output,
                   tokens_cache_read, tokens_cache_creation, estimated_cost_cents,
                   estimated_cost_currency
            FROM {self._table('model_breakdown')}
            FINAL
            {where_clause}
            ORDER BY date, actor_key, model
        """

        rows = self.state_manager.base_manager.client.execute(query)

        records = [{
            'date': row[0],
            'actor_type': row[1],
            'actor_key': row[2],
            'model': row[3],
            'tokens_input': row[4],
            'tokens_output': row[5],
            'tokens_cache_read': row[6],
            'tokens_cache_creation': row[7],
            'estimated_cost_cents': row[8],
            'estimated_cost_currency': row[9]
        } for row in rows]

        logger.info(f"Fetched {len(records)} usage_model_breakdown")

        if state_key not in self.state:
            self.state[state_key] = {}

        if records:
            max_exported_date = max(r['date'] if isinstance(r['date'], str) else r['date'].strftime('%Y-%m-%d') for r in records)
            self.state[state_key]['last_exported_date'] = max_exported_date

        return records

    # ========== SUMMARY STATS ==========

    def get_summary_stats(self) -> Dict[str, Any]:
        """
        Get summary statistics for all tables from ClickHouse.

        Returns:
            Dictionary with summary stats
        """
        # Usage metrics stats
        query = f"""
            SELECT
                COUNT(DISTINCT actor_key) as users_count,
                COUNT(*) as total_records,
                MIN(date) as first_date,
                MAX(date) as last_date,
                SUM(num_sessions) as total_sessions,
                SUM(loc_added) as total_loc_added,
                SUM(commits_by_claude_code) as total_commits
            FROM {self._table('usage_metrics')}
            FINAL
            WHERE actor_type = 'user_actor'
        """
        rows = self.state_manager.base_manager.client.execute(query)

        if rows:
            row = rows[0]
            metrics_stats = {
                'users_count': row[0],
                'total_records': row[1],
                'first_date': row[2] if isinstance(row[2], str) else (row[2].strftime('%Y-%m-%d') if row[2] else None),
                'last_date': row[3] if isinstance(row[3], str) else (row[3].strftime('%Y-%m-%d') if row[3] else None),
                'total_sessions': row[4],
                'total_loc_added': row[5],
                'total_commits': row[6]
            }
        else:
            metrics_stats = {}

        # Model breakdown stats
        query = f"SELECT COUNT(*) FROM {self._table('model_breakdown')} FINAL"
        rows = self.state_manager.base_manager.client.execute(query)
        model_breakdown_count = rows[0][0] if rows else 0

        return {
            'usage_metrics_daily': metrics_stats,
            'usage_model_breakdown': {
                'total': model_breakdown_count
            }
        }
