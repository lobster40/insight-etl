"""
Claude Analytics Provider - Real API implementation.

Uses UniversalHTTPClient with component composition.
"""

import sys
import os
from pathlib import Path
from typing import Iterator, Dict, Any, List

# Add core to path
core_path = Path(__file__).parent.parent.parent
sys.path.insert(0, str(core_path))

from core.client.http_client import UniversalHTTPClient
from core.client.components.auth import APIKeyAuth
from core.client.components.retry import ExponentialBackoffRetry, RetryExecutor
from core.client.components.pagination import CursorPagination
from core.client.cache_manager import CacheManager


class ClaudeAnalyticsProvider:
    """
    Claude Analytics provider.

    API: https://api.anthropic.com/v1/organizations/usage_report/claude_code
    Auth: x-api-key header
    Pagination: cursor-based
    """

    BASE_URL = "https://api.anthropic.com"
    ENDPOINT = "/v1/organizations/usage_report/claude_code"
    ANTHROPIC_VERSION = "2023-06-01"

    def __init__(self, api_key: str, max_retries: int = 3, enable_cache: bool = None):
        # Composition: build client from strategies
        auth = APIKeyAuth(api_key=api_key, header_name="x-api-key")

        retry_executor = RetryExecutor(
            strategy=ExponentialBackoffRetry(max_retries=5, base_delay=2.0, max_delay=30.0)
        )

        pagination = CursorPagination(
            page_key="page",
            has_more_key="has_more",
            next_page_key="next_page"
        )

        # Initialize cache manager (respects ETL_DEBUG_MODE env var)
        cache_manager = CacheManager(
            provider_name="claude",
            enabled=enable_cache
        )

        self.client = UniversalHTTPClient(
            base_url=self.BASE_URL,
            auth=auth,
            retry_executor=retry_executor,
            pagination=pagination,
            cache_manager=cache_manager,
            additional_headers={
                "anthropic-version": self.ANTHROPIC_VERSION,
                "User-Agent": "claude-analytics-etl/0.1.0"
            }
        )

    def fetch_all_pages(self, starting_at: str, limit: int = None) -> Iterator[Dict[str, Any]]:
        """
        Fetch all pages using pagination.

        Args:
            starting_at: Start date in YYYY-MM-DD format
            limit: Optional limit per page

        Yields:
            Page response dict
        """
        initial_params = {"starting_at": starting_at}
        if limit:
            initial_params["limit"] = limit

        return self.client.paginate(self.ENDPOINT, initial_params=initial_params)

    def fetch_all_records(self, starting_at: str, limit: int = None) -> List[Dict[str, Any]]:
        """Fetch all records from all pages."""
        all_records = []
        for page in self.fetch_all_pages(starting_at, limit):
            all_records.extend(page.get("data", []))
        return all_records

    def fetch_analytics_parallel(
        self,
        start_date: str,
        end_date: str,
        emails: List[str],
        max_workers: int = 50
    ) -> Dict[str, Dict[str, Any]]:
        """
        Fetch Claude analytics for multiple users in parallel.

        Note: Claude API returns data by date range, not by individual user.
        This method fetches the entire date range once, then filters by user.
        For reconciliation of specific user-date combinations, this may result
        in redundant fetching, but it's the most efficient given the API design.

        Uses ThreadPoolExecutor with rate limiting. Processes all emails
        from the provided list without artificial limits.

        Args:
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            emails: List of user emails (ALL users, no limits)
            max_workers: Parallel workers (default: 50)

        Returns:
            Dict mapping email -> {'data': {...}, 'error': str or None}
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed
        import random
        import time
        import logging

        logger = logging.getLogger(__name__)
        results = {}

        # Fetch all data for the date range (Claude API doesn't support per-user filtering)
        try:
            all_records = self.fetch_all_records(starting_at=start_date)
            logger.info(f"Fetched {len(all_records)} total records from {start_date} to {end_date}")

            # Group by email
            records_by_email = {}
            for record in all_records:
                actor = record.get('actor', {})
                if actor.get('type') == 'user_actor':
                    email = actor.get('email_address', '')
                    if email and email in emails:
                        if email not in records_by_email:
                            records_by_email[email] = []
                        records_by_email[email].append(record)

            # Build results for all requested emails
            for email in emails:
                if email in records_by_email:
                    results[email] = {'data': records_by_email[email], 'error': None}
                else:
                    results[email] = {'data': [], 'error': None}

            logger.info(f"✅ Completed fetch for {len(results)} users ({len(records_by_email)} with data)")
            return results

        except Exception as e:
            logger.error(f"Failed to fetch analytics: {e}")
            # Return error for all users
            for email in emails:
                results[email] = {'data': None, 'error': str(e)}
            return results

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False
