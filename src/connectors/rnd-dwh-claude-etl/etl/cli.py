"""
CLI for Claude Analytics ETL.

Usage:
    python -m etl.cli sync --start-date 2026-01-01
    python -m etl.cli sync --incremental
"""

import os
import sys
import argparse
import logging
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv

# Add core to path (works both locally and in Docker)
if Path('/app/core').exists():
    # Docker environment: core is at /app/core
    sys.path.insert(0, '/app')
else:
    # Local development: core is relative to project root
    core_path = Path(__file__).parent.parent.parent
    sys.path.insert(0, str(core_path))

from core.state.clickhouse_manager import ClickHouseStateManager
from core.client.cache_manager import CacheManager
from .provider import ClaudeAnalyticsProvider
from .normalizer import Normalizer
from .state_extensions import ClaudeStateExtensions
from .messages_client import MessagesAPIClient

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def get_required_env(key: str) -> str:
    """Get required environment variable."""
    value = os.getenv(key)
    if not value:
        raise ValueError(f"{key} not set. Add to .env file or set as environment variable.")
    return value


def get_state_manager():
    """Get ClickHouse state manager."""
    logger.info("Using ClickHouse storage")
    base_manager = ClickHouseStateManager()
    return ClaudeStateExtensions(base_manager)


def sync_command(args):
    """Sync data from Claude Analytics API."""
    logger.info("Starting Claude Analytics sync...")

    # Get API key
    api_key = get_required_env('CLAUDE_ADMIN_API_KEY')

    # Initialize state manager (ClickHouse)
    state_manager = get_state_manager()

    # Determine start date
    if args.incremental:
        # Get last synced date from state
        last_date = state_manager.get_last_synced_date('user_actor', 'default')
        if last_date:
            start_date = last_date[:10]  # normalize to YYYY-MM-DD (may be stored as ISO datetime)
            logger.info(f"Incremental sync from {start_date}")
        else:
            # First run - default to last 7 days
            start_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
            logger.info(f"First run - syncing from {start_date}")
    else:
        start_date = args.start_date
        logger.info(f"Full sync from {start_date}")

    # Sync data
    run_id = str(uuid.uuid4())
    normalizer = Normalizer()

    # Calculate end date (yesterday to avoid incomplete current day data)
    end_date = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')

    try:
        with ClaudeAnalyticsProvider(api_key=api_key) as provider:
            logger.info(f"Fetching data from API for date range: {start_date} to {end_date}")

            # Calculate reload cutoff date (always reload last N days to catch late-arriving data)
            reload_recent_days = args.reload_recent_days
            today = datetime.now().date()
            reload_cutoff = today - timedelta(days=reload_recent_days)

            logger.info(f"🔄 RELOAD_RECENT_DAYS={reload_recent_days}: Will always reload data from {reload_cutoff.strftime('%Y-%m-%d')} onwards")

            # Get already synced dates (for old data optimization)
            synced_dates = set()
            try:
                result = state_manager.base_manager.client.execute(f"""
                    SELECT DISTINCT date FROM {state_manager.base_manager._table('usage_metrics')} FINAL
                    WHERE date >= '{start_date}' AND date < '{reload_cutoff.strftime('%Y-%m-%d')}'
                """)
                synced_dates = {row[0] for row in result}
                if synced_dates:
                    logger.info(f"Found {len(synced_dates)} already synced dates (will skip old ones)")
            except Exception as e:
                logger.warning(f"Could not check synced dates: {e}")

            # Iterate through each day in the range
            all_records = []
            day_actor_keys = {}  # {date_str: set of actor_keys} for messages gap-fill
            current = datetime.strptime(start_date, '%Y-%m-%d')
            end = datetime.strptime(end_date, '%Y-%m-%d')
            skipped_count = 0

            while current <= end:
                current_date = current.strftime('%Y-%m-%d')
                current_date_obj = current.date()

                # Check if we should skip this date (old + already synced)
                if current_date_obj < reload_cutoff and current_date in synced_dates:
                    logger.debug(f"⏭️  Skipping {current_date} (already synced, before reload cutoff)")
                    skipped_count += 1
                    current += timedelta(days=1)
                    continue

                # Fetch data (either missing old date OR recent date to reload)
                is_recent = current_date_obj >= reload_cutoff
                status_emoji = "🔄" if is_recent else "📥"
                logger.info(f"{status_emoji} Fetching data for {current_date}{'  (RELOAD recent)' if is_recent else ''}...")

                day_records = provider.fetch_all_records(starting_at=current_date)
                all_records.extend(day_records)
                logger.info(f"  ✅ {len(day_records)} records for {current_date}")

                # Collect actor keys seen from Claude Code API (for messages gap-fill)
                day_actor_keys[current_date] = {
                    normalizer._extract_actor_key(r.get('actor', {}))
                    for r in day_records
                }
                day_actor_keys[current_date].discard('')

                current += timedelta(days=1)

            if skipped_count > 0:
                logger.info(f"⏭️  Skipped {skipped_count} already synced dates")
            logger.info(f"✅ Fetched {len(all_records)} total records")

            # Show sample
            if all_records:
                logger.info("Sample record:")
                sample = all_records[0]
                logger.info(f"  Date: {sample.get('date')}")
                logger.info(f"  Actor: {sample.get('actor', {}).get('type')}")
                core_metrics = sample.get('core_metrics', {})
                logger.info(f"  Sessions: {core_metrics.get('num_sessions', 0)}")

            # Normalize and save to ClickHouse
            if all_records:
                logger.info("Normalizing and saving data...")
                metrics_records, model_breakdown_records = normalizer.normalize_batch(all_records)

                # Save to database
                state_manager.save_usage_batch(metrics_records, model_breakdown_records)
                logger.info(f"✅ Saved {len(metrics_records)} metrics records and {len(model_breakdown_records)} model breakdown records")

                # Gap-fill from Messages API for users absent from Claude Code API
                try:
                    messages_provider = MessagesAPIClient(api_key=api_key)
                    for date, actor_keys in day_actor_keys.items():
                        usage = messages_provider.fetch_usage_by_email(date)
                        gaps = {email: models for email, models in usage.items() if email not in actor_keys}
                        if gaps:
                            state_manager.save_messages_gaps(date, gaps)
                    messages_provider.close()
                except Exception as e:
                    logger.warning(f"⚠️  Messages API gap-fill failed: {e}")

                # Update sync state
                latest_date = max(r.get('date', start_date) for r in all_records)[:10]
                state_manager.update_state(
                    actor_type='user_actor',
                    actor_key='default',
                    last_successful_date=latest_date,
                    window_start=start_date,
                    window_end=end_date
                )

                state_manager.record_sync_run({
                    'run_id': run_id,
                    'actor_type': 'user_actor',
                    'actor_key': 'default',
                    'window_start': start_date,
                    'window_end': end_date,
                    'status': 'SUCCEEDED',
                    'started_at': datetime.now().isoformat(),
                    'finished_at': datetime.now().isoformat(),
                    'record_count': len(all_records),
                    'page_count': 1
                })

        logger.info("✅ Sync completed!")

    except Exception as e:
        logger.error(f"❌ Sync failed: {e}")
        state_manager.record_sync_run({
            'run_id': run_id,
            'status': 'FAILED',
            'started_at': datetime.now().isoformat(),
            'finished_at': datetime.now().isoformat(),
            'error_type': type(e).__name__
        })
        sys.exit(1)


def reconcile_command(args):
    """Reconcile missing user-date combinations."""
    from .reconcile import ClaudeReconciler

    logger.info("Starting reconciliation...")
    state_manager = get_state_manager()
    api_key = get_required_env('CLAUDE_ADMIN_API_KEY')

    with ClaudeAnalyticsProvider(api_key=api_key) as provider:
        reconciler = ClaudeReconciler(provider, state_manager)

        stats = reconciler.reconcile_analytics_data(
            max_workers=args.max_workers or 25,
            max_combinations=args.max_combinations
        )

        logger.info(f"✅ Reconciliation completed: {stats}")


def stats_command(args):
    """Show reconciliation statistics."""
    from .reconcile import ClaudeReconciler

    state_manager = get_state_manager()
    api_key = get_required_env('CLAUDE_ADMIN_API_KEY')

    with ClaudeAnalyticsProvider(api_key=api_key) as provider:
        reconciler = ClaudeReconciler(provider, state_manager)
        stats = reconciler.get_reconciliation_statistics()

        print("\n" + "="*50)
        print("  Claude Analytics Reconciliation Statistics")
        print("="*50)
        print(f"Total users:           {stats.get('total_users', 0)}")
        print(f"Total days:            {stats.get('total_days', 0)}")
        print(f"Total combinations:    {stats.get('total_combinations', 0)}")
        print(f"With data:             {stats.get('combinations_with_data', 0)}")
        print(f"Confirmed no data:     {stats.get('confirmed_no_data', 0)}")
        print(f"Recent failures (7d):  {stats.get('recent_failures', 0)}")
        print(f"Coverage:              {stats.get('coverage_percentage', 0)}%")
        print("="*50 + "\n")


def export_command(args):
    """Export data in specified format."""
    import json

    state_manager = get_state_manager()

    state = {}
    if args.state:
        state = json.loads(args.state)

    # Pre-export reconciliation
    if args.reconcile_before_export:
        api_key = get_required_env('CLAUDE_ADMIN_API_KEY')

        with ClaudeAnalyticsProvider(api_key=api_key) as provider:
            from .reconcile import ClaudeReconciler
            reconciler = ClaudeReconciler(provider, state_manager)
            reconciler.reconcile_analytics_data(max_workers=25)

    # Export
    if args.format == 'singer':
        from .exporters.singer_exporter import SingerExporter
        exporter = SingerExporter(state_manager, state)
        result = exporter.export()

        # Print state to stderr
        print(json.dumps(result['state']), file=sys.stderr)


def cache_list_command(args):
    """List cached responses."""
    import json

    cache_manager = CacheManager(provider_name="claude")
    cache_info = cache_manager.list_cache()

    print("\n" + "="*50)
    print("  Claude ETL Cache Statistics")
    print("="*50)
    print(f"Total files:       {cache_info['total_files']}")
    print(f"Cache size:        {cache_info['cache_size_mb']:.2f} MB")
    print("="*50)

    if cache_info['files']:
        print("\nRecent cached responses:")
        for file_info in cache_info['files'][:10]:  # Show latest 10
            print(f"  {file_info['file']}")
            print(f"    URL:        {file_info.get('url', 'N/A')}")
            print(f"    Status:     {file_info.get('status_code', 'N/A')}")
            print(f"    Cached at:  {file_info.get('cached_at', 'N/A')}")
            print(f"    Size:       {file_info['size_kb']:.2f} KB")
            print()
    print()


def cache_clear_command(args):
    """Clear cache."""
    cache_manager = CacheManager(provider_name="claude")

    if args.confirm:
        cache_manager.clear_cache()
        logger.info("✅ Cache cleared successfully")
    else:
        cache_info = cache_manager.list_cache()
        print(f"\n⚠️  About to clear {cache_info['total_files']} cached files ({cache_info['cache_size_mb']:.2f} MB)")
        print("Run with --confirm to proceed")
        print("Example: python -m etl.cli cache clear --confirm\n")


def main():
    """Main CLI entry point."""
    # Load .env if exists (local dev)
    load_dotenv()

    parser = argparse.ArgumentParser(description='Claude Analytics ETL')
    subparsers = parser.add_subparsers(dest='command', help='Commands')

    # Sync command
    sync_parser = subparsers.add_parser('sync', help='Sync data from API')
    sync_parser.add_argument(
        '--start-date',
        help='Start date (YYYY-MM-DD)'
    )
    sync_parser.add_argument(
        '--incremental',
        action='store_true',
        help='Incremental sync from last synced date'
    )
    sync_parser.add_argument('--max-workers', type=int, default=50, help='Max parallel workers')
    sync_parser.add_argument(
        '--reload-recent-days',
        type=int,
        default=2,
        help='Number of recent days to always reload (default: 2, to catch late-arriving data)'
    )

    # Reconcile command
    reconcile_parser = subparsers.add_parser('reconcile', help='Reconcile missing data')
    reconcile_parser.add_argument('--max-workers', type=int, default=25, help='Max parallel workers')
    reconcile_parser.add_argument('--max-combinations', type=int, help='Max combinations to process')

    # Stats command
    stats_parser = subparsers.add_parser('stats', help='Show reconciliation statistics')

    # Export command
    export_parser = subparsers.add_parser('export', help='Export data')
    export_parser.add_argument('--format', choices=['singer'], required=True, help='Export format')
    export_parser.add_argument('--state', help='State JSON')
    export_parser.add_argument('--reconcile-before-export', action='store_true', help='Reconcile before export')

    # Cache commands
    cache_parser = subparsers.add_parser('cache', help='Manage debug cache')
    cache_subparsers = cache_parser.add_subparsers(dest='cache_command', help='Cache commands')

    # cache list
    cache_list_parser = cache_subparsers.add_parser('list', help='List cached responses')

    # cache clear
    cache_clear_parser = cache_subparsers.add_parser('clear', help='Clear cache')
    cache_clear_parser.add_argument('--confirm', action='store_true', help='Confirm cache clear')

    args = parser.parse_args()

    if args.command == 'sync':
        if not args.start_date and not args.incremental:
            parser.error("Either --start-date or --incremental required")
        sync_command(args)
    elif args.command == 'reconcile':
        reconcile_command(args)
    elif args.command == 'stats':
        stats_command(args)
    elif args.command == 'export':
        export_command(args)
    elif args.command == 'cache':
        if args.cache_command == 'list':
            cache_list_command(args)
        elif args.cache_command == 'clear':
            cache_clear_command(args)
        else:
            cache_parser.print_help()
            sys.exit(1)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == '__main__':
    main()
