"""
State manager extensions для Claude Analytics.

Добавляет Claude-specific методы и таблицы (только ClickHouse).
"""

import os
from typing import Dict, Any, List, Tuple
from datetime import datetime
from dotenv import load_dotenv


class ClaudeStateExtensions:
    """
    Wrapper для state manager с Claude-specific extensions.

    Adds:
    - analytics_sync_status table (for reconciliation and failure tracking)
    - Methods for tracking sync attempts and finding missing data
    """

    def __init__(self, base_manager):
        """
        Initialize with ClickHouse state manager.

        Args:
            base_manager: ClickHouseStateManager
        """
        self.base_manager = base_manager

        # Load table prefix from environment
        load_dotenv()
        self.table_prefix = os.getenv('TABLE_PREFIX', '')
        if self.table_prefix:
            print(f"📋 Using table prefix: '{self.table_prefix}'")

        self._init_claude_schema()

    def _table(self, name: str) -> str:
        """Get table name with prefix from environment."""
        return f"{self.table_prefix}{name}"

    def _init_claude_schema(self):
        """Initialize Claude-specific tables in ClickHouse."""
        # Analytics sync status table (for reconciliation and failure tracking)
        self.base_manager.client.execute(f"""
            CREATE TABLE IF NOT EXISTS {self._table('analytics_sync_status')} (
                email String,
                day String,
                sync_attempted_datetime DateTime,
                sync_successful UInt8,
                has_data Nullable(UInt8),
                error_message Nullable(String)
            ) ENGINE = ReplacingMergeTree(sync_attempted_datetime)
            ORDER BY (email, day)
        """)

    def record_sync_status(
        self,
        email: str,
        day: str,
        sync_successful: bool,
        has_data: bool = None,
        error_message: str = None
    ) -> None:
        """
        Record sync status for an email-day combination.

        Args:
            email: User email
            day: Date (YYYY-MM-DD)
            sync_successful: Whether sync succeeded
            has_data: Whether data was found (None if sync failed)
            error_message: Error message if sync failed
        """
        self.base_manager.client.execute(
            f"""INSERT INTO {self._table('analytics_sync_status')}
               (email, day, sync_attempted_datetime, sync_successful, has_data, error_message)
               VALUES""",
            [{
                'email': email,
                'day': day,
                'sync_attempted_datetime': datetime.now(),
                'sync_successful': 1 if sync_successful else 0,
                'has_data': 1 if has_data else (0 if has_data is False else None),
                'error_message': error_message
            }]
        )

    def get_failed_syncs(self, days_back: int = 7) -> List[Tuple[str, str]]:
        """
        Get email-day combinations with failed syncs in recent days.

        Args:
            days_back: Number of days to look back

        Returns:
            List of (email, day) tuples
        """
        query = f"""
            SELECT email, day
            FROM {self._table('analytics_sync_status')}
            FINAL
            WHERE sync_successful = 0
            AND sync_attempted_datetime >= now() - INTERVAL {days_back} DAY
        """
        rows = self.base_manager.client.execute(query)
        return [(row[0], row[1]) for row in rows]

    def get_users_needing_reconciliation(self, active_emails: set = None) -> List[Tuple[str, str]]:
        """
        Get email-day combinations that need reconciliation.

        Finds failed syncs or missing data in last 30 days.

        Args:
            active_emails: Set of currently active user emails (optional filter)

        Returns:
            List of (email, day) tuples that need reconciliation
        """
        # Find failed syncs from analytics_sync_status
        query = f"""
            SELECT DISTINCT email, day
            FROM {self._table('analytics_sync_status')} FINAL
            WHERE sync_successful = 0
            AND sync_attempted_datetime >= now() - INTERVAL 30 DAY
        """

        if active_emails:
            # Filter by active emails
            emails_list = ','.join(f"'{e}'" for e in active_emails)
            query += f" AND email IN ({emails_list})"

        query += " ORDER BY day DESC, email"

        try:
            rows = self.base_manager.client.execute(query)
            result = [(row[0], row[1]) for row in rows]
            if result:
                print(f"📋 Found {len(result)} failed syncs in last 30 days")
            return result
        except Exception as e:
            print(f"⚠️  Could not check failed syncs: {e}")
            return []

    def get_users_without_data(self, active_emails: set = None) -> List[str]:
        """
        Get users that have no analytics data at all.

        Cross-references active emails with users who have data.

        Args:
            active_emails: Set of currently active user emails

        Returns:
            List of emails without any analytics data
        """
        if not active_emails:
            return []

        # Get users with data from usage_metrics_daily table
        query = f"""
            SELECT DISTINCT actor_key as email
            FROM {self._table('usage_metrics')} FINAL
            WHERE actor_type = 'user_actor'
            AND actor_key != '' AND actor_key IS NOT NULL
        """

        try:
            rows = self.base_manager.client.execute(query)
            users_with_data = {row[0] for row in rows if row[0]}

            # Find difference: active emails WITHOUT data
            users_without_data = active_emails - users_with_data

            if users_without_data:
                print(f"📋 Found {len(users_without_data)} active users without any analytics data")

            return list(users_without_data)
        except Exception as e:
            print(f"⚠️  Could not check users without data: {e}")
            return []

    def save_messages_gaps(self, date: str, gaps: Dict[str, Dict[str, Dict]]) -> None:
        """
        Save token usage for users absent from Claude Code Analytics API.

        Inserts only into usage_model_breakdown (actual token counts, per model).
        Does NOT touch usage_metrics_daily — no Claude Code activity data available.
        ClickHouse ReplacingMergeTree deduplicates on re-runs.

        Args:
            date: Date in YYYY-MM-DD format
            gaps: {email: {model: {uncached_input_tokens, cache_creation_tokens,
                                   cache_read_tokens, output_tokens, estimated_cost_cents}}}
        """
        if not gaps:
            return

        breakdown_rows = []
        date_iso = datetime.strptime(date, '%Y-%m-%d').strftime('%Y-%m-%dT00:00:00Z')

        for email, models in gaps.items():
            for model, tokens in models.items():
                breakdown_rows.append({
                    'date': date_iso,
                    'actor_type': 'api_actor',
                    'actor_key': email,
                    'model': model,
                    'tokens_input': tokens.get('uncached_input_tokens', 0),
                    'tokens_output': tokens.get('output_tokens', 0),
                    'tokens_cache_read': tokens.get('cache_read_tokens', 0),
                    'tokens_cache_creation': tokens.get('cache_creation_tokens', 0),
                    'estimated_cost_cents': tokens.get('estimated_cost_cents', 0),
                    'estimated_cost_currency': 'USD',
                })

        if not breakdown_rows:
            return

        t_breakdown = self._table('model_breakdown')
        self.base_manager.client.execute(
            f"INSERT INTO {t_breakdown} VALUES", breakdown_rows
        )

        print(f"  📨 Messages API gap-fill: saved {len(gaps)} users ({len(breakdown_rows)} rows) for {date}")

    # Delegate all other methods to base manager
    def __getattr__(self, name):
        """Delegate unknown attributes to base manager."""
        return getattr(self.base_manager, name)
