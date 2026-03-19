"""
Microsoft 365 Reports API Provider.

Fetches aggregated report data from Microsoft Graph Reports API.
Reports are returned as CSV files via 302 redirects.
"""

import csv
import io
import os
import logging
import time
import requests
from typing import List, Dict, Optional
from pathlib import Path
import sys

# Add parent directory to path to import core modules
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.client.http_client import UniversalHTTPClient
from core.client.components.auth import AuthStrategy
from core.client.components.retry import RetryExecutor, ExponentialBackoffRetry
from core.client.cache_manager import CacheManager

logger = logging.getLogger(__name__)


class M365ReportsProvider:
    """
    Provider for Microsoft 365 Reports API.

    Handles fetching and parsing CSV reports from Microsoft Graph.
    """

    def __init__(self, auth_strategy: AuthStrategy, enable_cache: bool = None):
        """
        Initialize M365 Reports Provider.

        Args:
            auth_strategy: Authentication strategy (BearerTokenAuth or AzureADCertAuth)
            enable_cache: Enable debug cache (default: from ETL_DEBUG_MODE env)
        """
        # Create retry executor with exponential backoff
        retry_executor = RetryExecutor(
            strategy=ExponentialBackoffRetry(
                max_retries=3,
                base_delay=2.0,
                max_delay=60.0
            )
        )

        # Initialize cache manager (respects ETL_DEBUG_MODE env var)
        cache_manager = CacheManager(
            provider_name="m365",
            enabled=enable_cache
        )

        self.client = UniversalHTTPClient(
            base_url="https://graph.microsoft.com",
            auth=auth_strategy,
            retry_executor=retry_executor,
            cache_manager=cache_manager,
            timeout=60
        )
        logger.info("M365 Reports Provider initialized")

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        pass

    # Backoff schedule for 429 retries (seconds): 1m, 2m, 4m, 6m, 10m
    _RETRY_DELAYS = [60, 120, 240, 360, 600]

    def _request_with_retry(self, url: str, headers: dict) -> requests.Response:
        """
        Make GET request with retry logic for 429 throttling.

        Respects Retry-After header if present, otherwise uses _RETRY_DELAYS schedule.
        """
        max_retries = len(self._RETRY_DELAYS)

        for attempt in range(max_retries + 1):
            response = requests.get(url, headers=headers, allow_redirects=True, timeout=60)

            if response.status_code == 429:
                if attempt == max_retries:
                    logger.error(f"API Error Response: {response.text[:1000]}")
                    response.raise_for_status()

                # Respect Retry-After header if present, else use schedule
                retry_after = response.headers.get('Retry-After')
                if retry_after:
                    try:
                        wait = float(retry_after)
                    except ValueError:
                        wait = self._RETRY_DELAYS[attempt]
                else:
                    wait = self._RETRY_DELAYS[attempt]

                logger.warning(
                    f"429 TenantThrottleThresholdExceeded — waiting {wait:.0f}s "
                    f"(attempt {attempt + 1}/{max_retries})"
                )
                time.sleep(wait)
                continue

            if response.status_code >= 400:
                logger.error(f"API Error Response: {response.text[:1000]}")
            response.raise_for_status()
            return response

        # Should not reach here
        response.raise_for_status()
        return response

    def fetch_email_activity_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch email activity user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with email activity data per user
        """
        if period:
            logger.info(f"Fetching email activity report (period={period})")
        else:
            logger.info(f"Fetching email activity report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getEmailActivityUserDetail',
            period=period,
            date=date,
            report_name='Email Activity'
        )

    def fetch_teams_activity_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Teams user activity user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with Teams activity data per user
        """
        if period:
            logger.info(f"Fetching Teams activity report (period={period})")
        else:
            logger.info(f"Fetching Teams activity report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getTeamsUserActivityUserDetail',
            period=period,
            date=date,
            report_name='Teams Activity'
        )

    def fetch_copilot_usage_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Microsoft 365 Copilot usage user detail report.

        Note: This is a BETA endpoint that returns JSON instead of CSV.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with Copilot usage data per user
        """
        if period:
            logger.info(f"Fetching Copilot usage report (period={period})")
        else:
            logger.info(f"Fetching Copilot usage report (date={date})")
        return self._fetch_copilot_json_report(
            '/beta/reports/getMicrosoft365CopilotUsageUserDetail',
            period=period,
            date=date
        )

    def fetch_office365_active_users(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Office 365 active user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with active user data
        """
        if period:
            logger.info(f"Fetching Office 365 active users report (period={period})")
        else:
            logger.info(f"Fetching Office 365 active users report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getOffice365ActiveUserDetail',
            period=period,
            date=date,
            report_name='Active Users'
        )

    def fetch_sharepoint_activity_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch SharePoint activity user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with SharePoint activity data per user
        """
        if period:
            logger.info(f"Fetching SharePoint activity report (period={period})")
        else:
            logger.info(f"Fetching SharePoint activity report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getSharePointActivityUserDetail',
            period=period,
            date=date,
            report_name='SharePoint Activity'
        )

    def fetch_onedrive_activity_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch OneDrive activity user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with OneDrive activity data per user
        """
        if period:
            logger.info(f"Fetching OneDrive activity report (period={period})")
        else:
            logger.info(f"Fetching OneDrive activity report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getOneDriveActivityUserDetail',
            period=period,
            date=date,
            report_name='OneDrive Activity'
        )

    def fetch_onedrive_usage_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch OneDrive usage account detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with OneDrive storage usage data per user
        """
        if period:
            logger.info(f"Fetching OneDrive usage report (period={period})")
        else:
            logger.info(f"Fetching OneDrive usage report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getOneDriveUsageAccountDetail',
            period=period,
            date=date,
            report_name='OneDrive Usage'
        )

    def fetch_yammer_activity_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Yammer activity user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with Yammer activity data per user
        """
        if period:
            logger.info(f"Fetching Yammer activity report (period={period})")
        else:
            logger.info(f"Fetching Yammer activity report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getYammerActivityUserDetail',
            period=period,
            date=date,
            report_name='Yammer Activity'
        )

    def fetch_m365_apps_usage_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Microsoft 365 Apps usage user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with M365 Apps usage data per user
        """
        if period:
            logger.info(f"Fetching M365 Apps usage report (period={period})")
        else:
            logger.info(f"Fetching M365 Apps usage report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getM365AppUserDetail',
            period=period,
            date=date,
            report_name='M365 Apps Usage'
        )

    def fetch_email_app_usage_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch email app usage user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with email app usage data per user
        """
        if period:
            logger.info(f"Fetching email app usage report (period={period})")
        else:
            logger.info(f"Fetching email app usage report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getEmailAppUsageUserDetail',
            period=period,
            date=date,
            report_name='Email App Usage'
        )

    def fetch_mailbox_usage_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch mailbox usage detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with mailbox storage usage data per user
        """
        if period:
            logger.info(f"Fetching mailbox usage report (period={period})")
        else:
            logger.info(f"Fetching mailbox usage report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getMailboxUsageDetail',
            period=period,
            date=date,
            report_name='Mailbox Usage'
        )

    def fetch_sharepoint_site_usage_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch SharePoint site usage detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with SharePoint site usage data
        """
        if period:
            logger.info(f"Fetching SharePoint site usage report (period={period})")
        else:
            logger.info(f"Fetching SharePoint site usage report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getSharePointSiteUsageDetail',
            period=period,
            date=date,
            report_name='SharePoint Site Usage'
        )

    def fetch_skype_activity_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Skype for Business activity user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with Skype for Business activity data per user
        """
        if period:
            logger.info(f"Fetching Skype for Business activity report (period={period})")
        else:
            logger.info(f"Fetching Skype for Business activity report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getSkypeForBusinessActivityUserDetail',
            period=period,
            date=date,
            report_name='Skype for Business Activity'
        )

    def fetch_skype_device_usage_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Skype for Business device usage user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with Skype device usage data per user
        """
        if period:
            logger.info(f"Fetching Skype for Business device usage report (period={period})")
        else:
            logger.info(f"Fetching Skype for Business device usage report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getSkypeForBusinessDeviceUsageUserDetail',
            period=period,
            date=date,
            report_name='Skype for Business Device Usage'
        )

    def fetch_forms_activity_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Microsoft Forms activity user detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with Forms activity data per user
        """
        if period:
            logger.info(f"Fetching Forms activity report (period={period})")
        else:
            logger.info(f"Fetching Forms activity report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getFormsUserActivityUserDetail',
            period=period,
            date=date,
            report_name='Forms Activity'
        )

    def fetch_groups_activity_report(self, period: Optional[str] = None, date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Microsoft 365 Groups activity detail report.

        Args:
            period: Report period (D7, D30, D90, D180) - mutually exclusive with date
            date: Specific date (YYYY-MM-DD) - mutually exclusive with period

        Returns:
            List of dictionaries with M365 Groups activity data
        """
        if period:
            logger.info(f"Fetching M365 Groups activity report (period={period})")
        else:
            logger.info(f"Fetching M365 Groups activity report (date={date})")
        return self._fetch_report(
            '/v1.0/reports/getOffice365GroupsActivityDetail',
            period=period,
            date=date,
            report_name='M365 Groups Activity'
        )

    def _fetch_report(self, endpoint: str, period: Optional[str] = None,
                     date: Optional[str] = None, report_name: str = '') -> List[Dict]:
        """
        Generic report fetcher.

        Microsoft Graph Reports API returns CSV via 302 redirect:
        1. Initial GET request returns 302 with Location header
        2. Follow redirect to download pre-authenticated CSV file
        3. Parse CSV to list of dictionaries

        Args:
            endpoint: API endpoint path
            period: Report period (D7, D30, D90, D180) - optional
            date: Specific date (YYYY-MM-DD) - optional
            report_name: Human-readable report name for logging

        Returns:
            List of dictionaries with parsed CSV data

        Note: Either period OR date must be provided (mutually exclusive)
        """
        try:
            # Validate parameters
            if not period and not date:
                raise ValueError("Either 'period' or 'date' parameter is required")
            if period and date:
                raise ValueError("Cannot specify both 'period' and 'date' parameters")

            # Construct URL with appropriate parameter
            if period:
                url = f"{self.client.base_url}{endpoint}(period='{period}')"
            else:
                url = f"{self.client.base_url}{endpoint}(date={date})"

            # Get auth headers
            headers = self.client.auth.get_headers()

            # Make request with 429 retry logic
            response = self._request_with_retry(url, headers)

            # Check if we got CSV content (allow csv, text, or octet-stream)
            content_type = response.headers.get('Content-Type', '')
            if 'json' in content_type.lower():
                # This endpoint should not return JSON - log error
                logger.error(f"API returned JSON instead of CSV for {report_name}. Response: {response.text[:500]}")
                return []

            # Parse CSV content
            csv_content = response.text

            if not csv_content.strip():
                logger.warning(f"{report_name} returned empty CSV")
                return []

            # Use CSV DictReader to parse
            reader = csv.DictReader(io.StringIO(csv_content))
            records = [row for row in reader]

            # Debug: log column names and sample for all reports to check Display Name
            if records:
                logger.info(f"📋 {report_name} CSV Columns: {list(records[0].keys())}")
                # Log sample record to check for display name
                sample = records[0]
                display_name_value = sample.get('Display Name', 'N/A')
                upn_value = sample.get('User Principal Name') or sample.get('Owner Principal Name') or 'N/A'
                logger.info(f"🔍 {report_name} Sample: UPN='{upn_value}', Display Name='{display_name_value}' (empty={display_name_value==''})")

            logger.info(f"✅ Fetched {len(records)} records from {report_name} report")
            return records

        except Exception as e:
            logger.error(f"Failed to fetch {report_name} report: {e}")
            raise

    def _fetch_copilot_json_report(self, endpoint: str, period: Optional[str] = None,
                                   date: Optional[str] = None) -> List[Dict]:
        """
        Fetch Copilot report that returns JSON instead of CSV.

        The beta Copilot endpoint returns JSON with a 'value' array instead of CSV.

        Args:
            endpoint: API endpoint path
            period: Report period (D7, D30, D90, D180) - optional
            date: Specific date (YYYY-MM-DD) - optional

        Returns:
            List of dictionaries with Copilot usage data
        """
        try:
            # Validate parameters
            if not period and not date:
                raise ValueError("Either 'period' or 'date' parameter is required")
            if period and date:
                raise ValueError("Cannot specify both 'period' and 'date' parameters")

            # Construct URL with appropriate parameter
            if period:
                url = f"{self.client.base_url}{endpoint}(period='{period}')"
            else:
                url = f"{self.client.base_url}{endpoint}(date={date})"

            # Get auth headers
            headers = self.client.auth.get_headers()

            # Make request with 429 retry logic
            response = self._request_with_retry(url, headers)

            # Parse JSON response
            data = response.json()
            records = data.get('value', [])

            # Convert JSON keys to match CSV format (camelCase to Title Case)
            converted_records = []
            for record in records:
                converted = {}
                for key, value in record.items():
                    # Skip nested array - we'll handle it separately
                    if key == 'copilotActivityUserDetailsByPeriod':
                        # Extract reportPeriod from nested array
                        if value and isinstance(value, list) and len(value) > 0:
                            report_period = value[0].get('reportPeriod', '')
                            converted['Report Period'] = str(report_period) if report_period else ''
                        continue

                    # Convert camelCase to Title Case to match CSV normalizer expectations
                    # e.g., "reportRefreshDate" -> "Report Refresh Date"
                    title_key = ''.join([' ' + c if c.isupper() else c for c in key]).strip()
                    title_key = ' '.join([word.capitalize() for word in title_key.split()])
                    converted[title_key] = value if value is not None else ''
                converted_records.append(converted)

            logger.info(f"✅ Fetched {len(converted_records)} records from Copilot Usage report")
            return converted_records

        except Exception as e:
            logger.error(f"Failed to fetch Copilot Usage report: {e}")
            raise

    def fetch_subscribed_skus(self) -> List[Dict]:
        """
        Fetch organization subscribed SKUs (licenses).

        This is NOT a Reports API endpoint - it's a regular Graph API call
        that returns JSON with license information.

        Returns:
            List of subscribed SKUs with details:
            - skuId: Unique identifier
            - skuPartNumber: License name (e.g., 'ENTERPRISEPACK')
            - capabilityStatus: Status (e.g., 'Enabled')
            - consumedUnits: Number of licenses assigned
            - prepaidUnits: Total licenses purchased
            - servicePlans: List of included services
        """
        logger.info("Fetching organization subscribed SKUs (licenses)")

        try:
            # Use regular Graph API endpoint (not Reports API)
            url = f"{self.client.base_url}/v1.0/subscribedSkus"
            headers = self.client.auth.get_headers()

            response = self._request_with_retry(url, headers)

            data = response.json()
            skus = data.get('value', [])

            logger.info(f"✅ Fetched {len(skus)} SKUs from organization")
            return skus

        except Exception as e:
            logger.error(f"Failed to fetch subscribed SKUs: {e}")
            raise

    def test_connection(self) -> bool:
        """
        Test connection to Microsoft Graph Reports API.

        Returns:
            True if connection successful, False otherwise
        """
        try:
            # Try to fetch a small report (use period for test)
            records = self.fetch_email_activity_report(period='D7')
            logger.info(f"✅ Connection test successful ({len(records)} records)")
            return True
        except Exception as e:
            logger.error(f"❌ Connection test failed: {e}")
            return False
