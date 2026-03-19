"""
Reconciliation module for Claude Analytics.

Finds and fills missing user-date combinations.
"""

import logging
from typing import Dict, Any, List, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class ClaudeReconciler:
    """
    Reconciler for finding and filling missing analytics data.

    ClickHouse ReplacingMergeTree handles deduplication, but NOT finding
    missing data. This reconciler identifies gaps and fills them.
    """

    def __init__(self, provider, state_manager):
        """
        Initialize reconciler.

        Args:
            provider: ClaudeAnalyticsProvider
            state_manager: ClaudeStateExtensions
        """
        self.provider = provider
        self.state_manager = state_manager
        logger.info("✅ Claude Reconciler initialized")

    def reconcile_analytics_data(
        self,
        max_workers: int = 25,
        max_combinations: int = None,
        start_date: str = '2025-01-01'
    ) -> Dict[str, Any]:
        """
        Reconcile missing user-date combinations.

        Steps:
        1. Find failed syncs from analytics_sync_status (last 30 days)
        2. Find users without any data at all
        3. Fetch missing data from API
        4. Save to ClickHouse

        Args:
            max_workers: Number of parallel workers (not used yet)
            max_combinations: Maximum combinations to process (for testing)
            start_date: Start date for users without data

        Returns:
            Stats dictionary
        """
        logger.info("🔍 Starting analytics data reconciliation...")

        # TODO: Get active users from API or config
        # For now, we'll only reconcile from analytics_sync_status table
        active_emails = None  # Set to None to get all from sync_status

        # Find missing combinations
        missing_combinations = self.state_manager.get_users_needing_reconciliation(active_emails)

        # Find users with NO data at all (if active_emails provided)
        users_without_data = self.state_manager.get_users_without_data(active_emails) if active_emails else []

        # Add all dates for users without data (from start_date to yesterday)
        yesterday = datetime.now().date() - timedelta(days=1)
        start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()

        for email in users_without_data:
            current = start_dt
            while current <= yesterday:
                missing_combinations.append((email, current.strftime('%Y-%m-%d')))
                current += timedelta(days=1)

        logger.info(f"📋 Found {len(missing_combinations)} combinations to reconcile")

        # Limit if specified (for testing)
        if max_combinations and len(missing_combinations) > max_combinations:
            logger.info(f"⚠️  Limiting to {max_combinations} combinations (found {len(missing_combinations)})")
            missing_combinations = missing_combinations[:max_combinations]

        if not missing_combinations:
            logger.info("✅ No data to reconcile. All combinations are accounted for.")
            return {
                'missing_found': 0,
                'processed': 0,
                'loaded': 0,
                'confirmed_no_data': 0,
                'errors': 0
            }

        # Reconcile (simple sequential version for now)
        stats = self._reconcile_sequential(missing_combinations)

        logger.info(f"✅ Reconciliation completed: {stats['processed']} processed, "
                   f"{stats['loaded']} loaded, {stats['confirmed_no_data']} no data, "
                   f"{stats['errors']} errors")

        return stats

    def _reconcile_sequential(self, combinations: List[Tuple[str, str]]) -> Dict[str, Any]:
        """
        Reconcile combinations sequentially.

        Args:
            combinations: List of (email, day) tuples

        Returns:
            Statistics dictionary
        """
        from .normalizer import Normalizer

        stats = {
            'missing_found': len(combinations),
            'processed': 0,
            'loaded': 0,
            'confirmed_no_data': 0,
            'errors': 0
        }

        normalizer = Normalizer()

        # Group by date for efficient API calls (Claude API returns all users per day)
        dates_to_fetch = {}
        for email, day in combinations:
            if day not in dates_to_fetch:
                dates_to_fetch[day] = []
            dates_to_fetch[day].append(email)

        logger.info(f"📅 Will fetch {len(dates_to_fetch)} unique dates")

        # Fetch each date
        for day, emails in sorted(dates_to_fetch.items()):
            try:
                logger.info(f"🔄 Fetching {day} (for {len(emails)} users)...")

                # Fetch data for this day
                records = self.provider.fetch_all_records(starting_at=day)

                if records:
                    # Normalize and save
                    metrics_records, model_breakdown_records = normalizer.normalize_batch(records)
                    self.state_manager.save_usage_batch(metrics_records, model_breakdown_records)

                    # Count how many of requested users got data
                    # Use normalizer to extract actor key for both user_actor and api_actor types
                    emails_with_data = {normalizer._extract_actor_key(r.get('actor', {})) for r in records}
                    emails_with_data.discard('')
                    loaded_count = len(emails_with_data & set(emails))

                    stats['loaded'] += loaded_count
                    stats['confirmed_no_data'] += len(emails) - loaded_count

                    # Record sync status
                    for email in emails:
                        has_data = email in emails_with_data
                        self.state_manager.record_sync_status(
                            email=email,
                            day=day,
                            sync_successful=True,
                            has_data=has_data
                        )

                    logger.info(f"  ✅ Loaded {len(records)} records ({loaded_count}/{len(emails)} users had data)")
                else:
                    # No data for any user on this day
                    stats['confirmed_no_data'] += len(emails)

                    for email in emails:
                        self.state_manager.record_sync_status(
                            email=email,
                            day=day,
                            sync_successful=True,
                            has_data=False
                        )

                    logger.info(f"  ⭕ No data for any user on {day}")

                stats['processed'] += len(emails)

            except Exception as e:
                logger.error(f"  ❌ Failed to reconcile {day}: {e}")
                stats['errors'] += len(emails)

                # Record failed attempts
                for email in emails:
                    self.state_manager.record_sync_status(
                        email=email,
                        day=day,
                        sync_successful=False,
                        error_message=str(e)
                    )

        return stats

    def get_reconciliation_statistics(self) -> Dict[str, Any]:
        """
        Stub method for reconciliation statistics.

        Returns:
            Empty stats dictionary
        """
        logger.warning("Reconciliation statistics are not available for ClickHouse.")
        return {}
