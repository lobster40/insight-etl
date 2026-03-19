"""
Test script for weekly sync logic.

Tests the week boundary calculations and week detection.
"""

from datetime import datetime, timedelta
import sys
from pathlib import Path

# Add etl to path
sys.path.insert(0, str(Path(__file__).parent))

from etl.cli import get_week_boundaries, is_week_complete, get_weeks_to_sync


def test_week_boundaries():
    """Test week boundary calculation."""
    print("=" * 60)
    print("TEST 1: Week Boundaries")
    print("=" * 60)

    # Test dates
    test_dates = [
        "2026-02-18",  # Wednesday (today)
        "2026-02-16",  # Monday
        "2026-02-22",  # Sunday
        "2026-01-01",  # Wednesday (start of year)
    ]

    for date_str in test_dates:
        date_obj = datetime.fromisoformat(date_str).date()
        monday, sunday = get_week_boundaries(date_obj)
        print(f"\nDate: {date_str} ({date_obj.strftime('%A')})")
        print(f"  Week: {monday} (Mon) to {sunday} (Sun)")


def test_week_completion():
    """Test if weeks are complete."""
    print("\n" + "=" * 60)
    print("TEST 2: Week Completion Check")
    print("=" * 60)

    today = datetime.utcnow().date()
    print(f"\nToday: {today.isoformat()} ({today.strftime('%A')})")

    # Test various Sundays
    test_sundays = [
        today - timedelta(days=14),  # 2 weeks ago
        today - timedelta(days=7),   # Last week
        today,                        # This week
        today + timedelta(days=7),   # Next week
    ]

    # Find current week's Sunday
    monday, current_sunday = get_week_boundaries(today)

    for sunday in test_sundays:
        # Make sure it's actually a Sunday
        if sunday.weekday() != 6:
            sunday = sunday - timedelta(days=sunday.weekday()) + timedelta(days=6)

        complete = is_week_complete(sunday)
        status = "✅ Complete" if complete else "⏳ Incomplete"
        print(f"\nSunday: {sunday.isoformat()} - {status}")


def test_weeks_to_sync():
    """Test getting weeks to sync."""
    print("\n" + "=" * 60)
    print("TEST 3: Weeks to Sync")
    print("=" * 60)

    today = datetime.utcnow().date()
    print(f"\nToday: {today.isoformat()} ({today.strftime('%A')})")

    # Scenario 1: Never synced before (start from Jan 1)
    print("\n--- Scenario 1: First sync from 2026-01-01 ---")
    weeks = get_weeks_to_sync(None, "2026-01-01")
    print(f"Weeks to sync: {len(weeks)}")
    if weeks:
        print(f"  First week ending: {weeks[0]}")
        print(f"  Last week ending: {weeks[-1]}")
        print(f"  All weeks:")
        for w in weeks:
            w_date = datetime.fromisoformat(w).date()
            monday = w_date - timedelta(days=6)
            print(f"    {monday} to {w}")

    # Scenario 2: Last synced 3 weeks ago
    print("\n--- Scenario 2: Last synced 3 weeks ago ---")
    three_weeks_ago = today - timedelta(days=21)
    monday, sunday = get_week_boundaries(three_weeks_ago)
    last_synced = sunday.isoformat()
    print(f"Last synced: {last_synced}")

    weeks = get_weeks_to_sync(last_synced)
    print(f"Weeks to sync: {len(weeks)}")
    if weeks:
        print(f"  First week ending: {weeks[0]}")
        print(f"  Last week ending: {weeks[-1]}")
        print(f"  All weeks:")
        for w in weeks:
            w_date = datetime.fromisoformat(w).date()
            monday = w_date - timedelta(days=6)
            print(f"    {monday} to {w}")

    # Scenario 3: Last synced this week (should return empty)
    print("\n--- Scenario 3: Last synced last Sunday (current week) ---")
    monday, sunday = get_week_boundaries(today)
    # Go back to last week's Sunday
    last_week_sunday = (sunday - timedelta(days=7)).isoformat()
    print(f"Last synced: {last_week_sunday}")

    weeks = get_weeks_to_sync(last_week_sunday)
    print(f"Weeks to sync: {len(weeks)}")
    if not weeks:
        print("  ✅ No complete weeks to sync (as expected)")
    else:
        print(f"  Weeks: {weeks}")


if __name__ == "__main__":
    test_week_boundaries()
    test_week_completion()
    test_weeks_to_sync()

    print("\n" + "=" * 60)
    print("All tests completed!")
    print("=" * 60)
