"""
CLI for M365 Reports ETL.

Main entry point for fetching Microsoft 365 Reports from Graph API.
"""

import argparse
import logging
import os
import sys
import time
from pathlib import Path
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Add core to path (works both locally and in Docker)
if Path('/app/core').exists():
    # Docker environment: core is at /app/core
    sys.path.insert(0, '/app')
else:
    # Local development: add parent directory to path
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from core.client.components.auth import BearerTokenAuth, AzureADCertAuth
from core.state.clickhouse_manager import ClickHouseStateManager

from etl.provider import M365ReportsProvider
from etl.normalizer import M365ReportsNormalizer
from etl.state_extensions import M365ReportsStateExtensions

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_required_env(key: str) -> str:
    """Get required environment variable or raise error."""
    value = os.getenv(key)
    if not value:
        raise ValueError(f"Missing required environment variable: {key}")
    return value


def get_auth_strategy():
    """
    Get authentication strategy based on M365_AUTH_METHOD env var.

    Supports:
    - 'certificate': Certificate-based auth (production)
    - 'token': Bearer token auth (development)

    Returns:
        AuthStrategy instance
    """
    auth_method = os.getenv('M365_AUTH_METHOD', 'token').lower()

    if auth_method == 'certificate':
        logger.info("Using certificate-based authentication")
        return AzureADCertAuth(
            tenant_id=get_required_env('M365_TENANT_ID'),
            client_id=get_required_env('M365_CLIENT_ID'),
            cert_thumbprint=get_required_env('M365_CERT_THUMBPRINT'),
            cert_path=get_required_env('M365_CERT_PATH')
        )
    else:
        logger.info("Using bearer token authentication")
        return BearerTokenAuth(token=get_required_env('M365_ACCESS_TOKEN'))


def get_state_manager():
    """
    Get ClickHouse state manager.

    Returns:
        M365ReportsStateExtensions wrapping ClickHouse manager
    """
    logger.info("Using ClickHouse state manager")
    base_manager = ClickHouseStateManager(
        host=os.getenv('CLICKHOUSE_HOST', 'localhost'),
        port=int(os.getenv('CLICKHOUSE_PORT', '9000')),
        database=os.getenv('CLICKHOUSE_DATABASE', 'analytics'),
        user=os.getenv('CLICKHOUSE_USER', 'default'),
        password=os.getenv('CLICKHOUSE_PASSWORD', '')
    )

    # Wrap with report extensions
    return M365ReportsStateExtensions(base_manager)


def get_week_boundaries(date_obj):
    """
    Get Monday and Sunday for the week containing the given date.

    Args:
        date_obj: datetime.date object

    Returns:
        Tuple of (monday, sunday) as date objects
    """
    # Get day of week (0=Monday, 6=Sunday)
    weekday = date_obj.weekday()

    # Calculate Monday of this week
    monday = date_obj - timedelta(days=weekday)

    # Calculate Sunday of this week
    sunday = monday + timedelta(days=6)

    return monday, sunday


def is_week_complete(sunday):
    """
    Check if a week (ending on given Sunday) is complete.

    A week is complete if the Sunday has passed (it's now Monday or later).

    Args:
        sunday: datetime.date object representing the Sunday of the week

    Returns:
        True if week is complete (today > sunday), False otherwise
    """
    today = datetime.utcnow().date()
    return today > sunday


def get_weeks_to_sync(last_synced_sunday, earliest_date=None):
    """
    Get list of complete weeks (Sundays) to sync.

    Args:
        last_synced_sunday: Last synced Sunday as ISO string (YYYY-MM-DD), or None
        earliest_date: Earliest date to start from (default: 180 days ago)

    Returns:
        List of Sunday dates (ISO strings) for complete weeks to sync
    """
    today = datetime.utcnow().date()

    # Get current week's Sunday
    current_monday, current_sunday = get_week_boundaries(today)

    # Determine start date
    if last_synced_sunday:
        # Start from next week after last sync
        last_sunday = datetime.fromisoformat(last_synced_sunday).date()
        start_monday = last_sunday + timedelta(days=1)  # Monday after last Sunday
    else:
        # First sync - use earliest_date or default to 180 days ago
        if earliest_date:
            start_date = datetime.fromisoformat(earliest_date).date()
        else:
            start_date = today - timedelta(days=180)
        start_monday, _ = get_week_boundaries(start_date)

    # Collect all complete weeks
    weeks = []
    current = start_monday

    while True:
        monday, sunday = get_week_boundaries(current)

        # Stop if this week is not complete yet
        if not is_week_complete(sunday):
            break

        weeks.append(sunday.isoformat())
        current = sunday + timedelta(days=1)  # Move to next week's Monday

    return weeks


def _sync_report(provider, normalizer, state_manager, report_type: str,
                 report_emoji: str, period: str = None, date: str = None):
    """
    Helper function to sync a single report type.

    Args:
        provider: M365ReportsProvider instance
        normalizer: M365ReportsNormalizer instance
        state_manager: State manager instance
        report_type: Report type
        report_emoji: Emoji for logging
        period: Report period (optional)
        date: Specific date (optional)

    Returns:
        Number of records saved
    """
    # Some Microsoft Graph report endpoints only support period=, not date=.
    # Skip them entirely when called in date mode — use a separate period= invocation.
    PERIOD_ONLY_REPORTS = {'copilot', 'mailbox-usage', 'onedrive-usage', 'sharepoint-sites'}
    if report_type in PERIOD_ONLY_REPORTS and date and not period:
        logger.info(
            f"⏭️  Skipping '{report_type}' — period-only report, not supported with date= "
            f"(date={date}). Run separately with --period."
        )
        return 0

    # Fetch records
    if report_type == 'email':
        records = provider.fetch_email_activity_report(period=period, date=date)
        normalized = normalizer.normalize_email_activity(records)
        saved = state_manager.save_email_activity_batch(normalized)
    elif report_type == 'teams':
        records = provider.fetch_teams_activity_report(period=period, date=date)
        normalized = normalizer.normalize_teams_activity(records)
        saved = state_manager.save_teams_activity_batch(normalized)
    elif report_type == 'copilot':
        records = provider.fetch_copilot_usage_report(period=period or 'D7')
        normalized = normalizer.normalize_copilot_usage(records)
        saved = state_manager.save_copilot_usage_batch(normalized)
    elif report_type == 'active-users':
        records = provider.fetch_office365_active_users(period=period, date=date)
        normalized = normalizer.normalize_office365_active_users(records)
        saved = state_manager.save_office365_active_users_batch(normalized)
    elif report_type == 'sharepoint':
        records = provider.fetch_sharepoint_activity_report(period=period, date=date)
        normalized = normalizer.normalize_sharepoint_activity(records)
        saved = state_manager.save_sharepoint_activity_batch(normalized)
    elif report_type == 'onedrive-activity':
        records = provider.fetch_onedrive_activity_report(period=period, date=date)
        normalized = normalizer.normalize_onedrive_activity(records)
        saved = state_manager.save_onedrive_activity_batch(normalized)
    elif report_type == 'onedrive-usage':
        records = provider.fetch_onedrive_usage_report(period=period, date=date)
        normalized = normalizer.normalize_onedrive_usage(records)
        saved = state_manager.save_onedrive_usage_batch(normalized)
    elif report_type == 'yammer':
        records = provider.fetch_yammer_activity_report(period=period, date=date)
        normalized = normalizer.normalize_yammer_activity(records)
        saved = state_manager.save_yammer_activity_batch(normalized)
    elif report_type == 'm365-apps':
        records = provider.fetch_m365_apps_usage_report(period=period, date=date)
        normalized = normalizer.normalize_m365_apps_usage(records)
        saved = state_manager.save_m365_apps_usage_batch(normalized)
    elif report_type == 'email-app-usage':
        records = provider.fetch_email_app_usage_report(period=period, date=date)
        normalized = normalizer.normalize_email_app_usage(records)
        saved = state_manager.save_email_app_usage_batch(normalized)
    elif report_type == 'mailbox-usage':
        records = provider.fetch_mailbox_usage_report(period=period, date=date)
        normalized = normalizer.normalize_mailbox_usage(records)
        saved = state_manager.save_mailbox_usage_batch(normalized)
    elif report_type == 'sharepoint-sites':
        records = provider.fetch_sharepoint_site_usage_report(period=period, date=date)
        normalized = normalizer.normalize_sharepoint_site_usage(records)
        saved = state_manager.save_sharepoint_site_usage_batch(normalized)
    elif report_type == 'groups':
        records = provider.fetch_groups_activity_report(period=period, date=date)
        normalized = normalizer.normalize_groups_activity(records)
        saved = state_manager.save_groups_activity_batch(normalized)
    else:
        raise ValueError(f"Unknown report type: {report_type}")

    return saved


def sync_command(args):
    """
    Sync M365 Reports from Graph API.

    Supports four modes:
    1. --weekly: Sync complete weeks (Monday-Sunday) only
    2. --incremental: Sync from last successful sync date to today
    3. --date YYYY-MM-DD: Sync specific date
    4. --period D7/D30/D90/D180: Sync period (default)

    Args:
        args: Parsed command-line arguments
    """
    # Validate mutually exclusive arguments
    exclusive_args = sum([bool(args.weekly), bool(args.incremental), bool(args.date)])
    if exclusive_args > 1:
        logger.error("Cannot specify multiple sync modes (--weekly, --incremental, --date)")
        sys.exit(1)

    try:
        # Initialize components
        auth = get_auth_strategy()
        state_manager = get_state_manager()
        normalizer = M365ReportsNormalizer()

        # Determine report types to sync
        if args.report_type == 'all':
            report_types = [
                'email', 'teams', 'copilot', 'active-users',
                'sharepoint', 'onedrive-activity', 'onedrive-usage',
                'yammer', 'm365-apps', 'email-app-usage', 'mailbox-usage',
                'sharepoint-sites', 'groups'
            ]
        else:
            report_types = [args.report_type]

        # Determine sync mode
        if args.weekly:
            logger.info("📆 Running in WEEKLY mode (Monday-Sunday)")
        elif args.incremental:
            logger.info("🔄 Running in INCREMENTAL mode")
        elif args.date:
            logger.info(f"📅 Running in DATE mode (date={args.date})")
        else:
            logger.info(f"📊 Running in PERIOD mode (period={args.period})")

        with M365ReportsProvider(auth_strategy=auth) as provider:
            for report_type in report_types:
                # Map report type to emoji
                emoji_map = {
                    'email': '📧',
                    'teams': '👥',
                    'copilot': '🤖',
                    'active-users': '👤',
                    'sharepoint': '📁',
                    'onedrive-activity': '☁️',
                    'onedrive-usage': '💾',
                    'yammer': '💬',
                    'm365-apps': '📱',
                    'email-app-usage': '📬',
                    'mailbox-usage': '📮',
                    'sharepoint-sites': '🏢',
                    'groups': '👥'
                }
                emoji = emoji_map.get(report_type, '📊')

                logger.info(f"{emoji} Syncing {report_type.title()} Report...")

                try:
                    if args.weekly:
                        # Weekly mode: sync only complete weeks (Monday-Sunday)
                        last_synced_week = state_manager.get_last_weekly_sync(report_type)

                        # Get weeks to sync (complete weeks only)
                        earliest = args.earliest_date if hasattr(args, 'earliest_date') and args.earliest_date else None
                        weeks_to_sync = get_weeks_to_sync(last_synced_week, earliest)

                        if not weeks_to_sync:
                            logger.info(f"⏭️  No complete weeks to sync for {report_type}")
                            logger.info(f"   Last synced: {last_synced_week or 'Never'}")
                            today = datetime.utcnow().date()
                            _, current_sunday = get_week_boundaries(today)
                            logger.info(f"   Current week ends: {current_sunday.isoformat()} (incomplete)")
                            continue

                        logger.info(f"📋 Found {len(weeks_to_sync)} complete week(s) to sync")
                        logger.info(f"   Week range: {weeks_to_sync[0]} to {weeks_to_sync[-1]}")

                        total_saved = 0
                        for sunday in weeks_to_sync:
                            # Calculate week boundaries for logging
                            sunday_date = datetime.fromisoformat(sunday).date()
                            monday = sunday_date - timedelta(days=6)

                            logger.info(f"  📅 Syncing week: {monday.isoformat()} to {sunday} ...")

                            try:
                                # Fetch data for the week using Sunday date with D7 period
                                saved = _sync_report(provider, normalizer, state_manager,
                                                   report_type, emoji, date=sunday)
                                total_saved += saved

                                # Update weekly sync state
                                state_manager.update_weekly_sync(report_type, sunday)
                                logger.info(f"  ✅ Week ending {sunday}: {saved} records")

                            except Exception as e:
                                logger.warning(f"  ⚠️  Week ending {sunday} failed: {e}")
                                # Don't update state on failure - will retry next time
                                # Continue with next week

                        logger.info(f"✅ {report_type.title()}: {total_saved} records saved ({len(weeks_to_sync)} weeks)")

                    elif args.incremental:
                        # Incremental mode: sync from last sync date to today
                        last_sync_date = state_manager.get_last_sync_date(report_type)

                        if not last_sync_date:
                            # First sync - use period
                            logger.warning(f"No previous sync found for {report_type}, using period {args.period}")
                            saved = _sync_report(provider, normalizer, state_manager,
                                               report_type, emoji, period=args.period)
                            # Update sync state with today's date
                            today = datetime.utcnow().date().isoformat()
                            state_manager.update_sync_date(report_type, today)
                        else:
                            # Sync missing dates from last sync to today
                            last_date = datetime.fromisoformat(last_sync_date).date()
                            today = datetime.utcnow().date()

                            # Calculate dates to sync (excluding last_date, up to today)
                            current_date = last_date + timedelta(days=1)
                            total_saved = 0

                            while current_date <= today:
                                date_str = current_date.isoformat()
                                logger.info(f"  Syncing {report_type} for {date_str}...")

                                try:
                                    saved = _sync_report(provider, normalizer, state_manager,
                                                       report_type, emoji, date=date_str)
                                    total_saved += saved
                                    state_manager.update_sync_date(report_type, date_str)
                                    logger.info(f"  ✅ {date_str}: {saved} records")
                                except Exception as e:
                                    logger.warning(f"  ⚠️  {date_str} failed: {e}")
                                    # Continue with next date

                                current_date += timedelta(days=1)

                            logger.info(f"✅ {report_type.title()}: {total_saved} records saved (incremental)")

                    elif args.date:
                        # Date mode: sync specific date
                        saved = _sync_report(provider, normalizer, state_manager,
                                           report_type, emoji, date=args.date)
                        state_manager.update_sync_date(report_type, args.date)
                        logger.info(f"✅ {report_type.title()}: {saved} records saved (date={args.date})")

                    else:
                        # Period mode: sync period (default)
                        saved = _sync_report(provider, normalizer, state_manager,
                                           report_type, emoji, period=args.period)
                        # Update sync state with today's date
                        today = datetime.utcnow().date().isoformat()
                        state_manager.update_sync_date(report_type, today)
                        logger.info(f"✅ {report_type.title()}: {saved} records saved (period={args.period})")

                except Exception as e:
                    logger.error(f"❌ {report_type.title()} failed: {e}")
                    if len(report_types) == 1:
                        # If syncing single report, re-raise
                        raise
                    # Otherwise continue with other reports

                # Pause between reports to avoid tenant throttling
                if report_type != report_types[-1]:
                    inter_report_delay = float(os.getenv('M365_INTER_REPORT_DELAY', '5'))
                    logger.info(f"⏳ Waiting {inter_report_delay:.0f}s before next report...")
                    time.sleep(inter_report_delay)

        logger.info("🎉 Sync completed successfully!")

    except KeyboardInterrupt:
        logger.warning("⚠️  Sync interrupted by user")
        sys.exit(1)
    except Exception as e:
        logger.error(f"❌ Sync failed: {e}", exc_info=True)
        sys.exit(1)


def test_command(args):
    """
    Test connection to Microsoft Graph Reports API.

    Args:
        args: Parsed command-line arguments
    """
    logger.info("Testing connection to Microsoft Graph Reports API...")

    try:
        auth = get_auth_strategy()

        with M365ReportsProvider(auth_strategy=auth) as provider:
            success = provider.test_connection()

            if success:
                logger.info("✅ Connection test successful!")
                sys.exit(0)
            else:
                logger.error("❌ Connection test failed")
                sys.exit(1)

    except Exception as e:
        logger.error(f"❌ Connection test failed: {e}", exc_info=True)
        sys.exit(1)


def main():
    """Main CLI entry point."""
    # Load environment variables
    load_dotenv()

    # Create argument parser
    parser = argparse.ArgumentParser(
        description='M365 Reports ETL - Sync aggregated Microsoft 365 reports',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Weekly sync (recommended for weekly reporting - only syncs complete weeks)
  python -m etl.cli sync --weekly

  # Weekly sync with custom start date
  python -m etl.cli sync --weekly --earliest-date 2026-01-01

  # Weekly sync for specific report
  python -m etl.cli sync --report-type email --weekly

  # Incremental sync (recommended for daily automation)
  python -m etl.cli sync --incremental

  # Incremental sync for specific report
  python -m etl.cli sync --report-type email --incremental

  # Sync specific date
  python -m etl.cli sync --date 2026-02-10

  # Sync all reports for last 7 days (full sync)
  python -m etl.cli sync --period D7

  # Sync only email activity for last 30 days
  python -m etl.cli sync --report-type email --period D30

  # Sync SharePoint activity
  python -m etl.cli sync --report-type sharepoint --incremental

  # Sync OneDrive activity and usage
  python -m etl.cli sync --report-type onedrive-activity --incremental
  python -m etl.cli sync --report-type onedrive-usage --period D7

  # Sync Yammer and M365 Apps
  python -m etl.cli sync --report-type yammer --incremental
  python -m etl.cli sync --report-type m365-apps --period D30

  # Test connection
  python -m etl.cli test
        """
    )

    subparsers = parser.add_subparsers(dest='command', help='Command to execute')

    # Sync command
    sync_parser = subparsers.add_parser('sync', help='Sync reports from Microsoft Graph')
    sync_parser.add_argument(
        '--report-type',
        choices=[
            'all', 'email', 'teams', 'copilot', 'active-users',
            'sharepoint', 'onedrive-activity', 'onedrive-usage',
            'yammer', 'm365-apps', 'email-app-usage', 'mailbox-usage',
            'sharepoint-sites', 'groups'
        ],
        default='all',
        help='Type of report to sync (default: all)'
    )

    # Sync mode arguments
    sync_parser.add_argument(
        '--weekly',
        action='store_true',
        help='Weekly sync - only syncs complete weeks (Monday-Sunday). Checks if current week is complete.'
    )
    sync_parser.add_argument(
        '--incremental',
        action='store_true',
        help='Incremental sync from last successful sync date to today'
    )
    sync_parser.add_argument(
        '--date',
        type=str,
        metavar='YYYY-MM-DD',
        help='Sync specific date (e.g., 2026-02-10)'
    )
    sync_parser.add_argument(
        '--period',
        choices=['D7', 'D30', 'D90', 'D180'],
        default='D7',
        help='Report period - used for full sync or first incremental sync (default: D7)'
    )
    sync_parser.add_argument(
        '--earliest-date',
        type=str,
        metavar='YYYY-MM-DD',
        help='Earliest date to start from for weekly sync (default: 180 days ago)'
    )

    # Test command
    test_parser = subparsers.add_parser('test', help='Test connection to Microsoft Graph')

    # Parse arguments
    args = parser.parse_args()

    # Execute command
    if args.command == 'sync':
        sync_command(args)
    elif args.command == 'test':
        test_command(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == '__main__':
    main()
