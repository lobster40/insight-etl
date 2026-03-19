"""
State extensions for M365 Reports ETL.

Extends core state managers with report-specific tables and methods.
"""

import os
import logging
from typing import List, Dict
from dotenv import load_dotenv
from datetime import datetime

logger = logging.getLogger(__name__)


# Table schemas for ClickHouse
EMAIL_ACTIVITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    last_activity_date Nullable(String),
    send_count UInt32 DEFAULT 0,
    receive_count UInt32 DEFAULT 0,
    read_count UInt32 DEFAULT 0,
    meeting_created_count UInt32 DEFAULT 0,
    meeting_interacted_count UInt32 DEFAULT 0,
    assigned_products Nullable(String),
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

TEAMS_ACTIVITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    tenant_display_name Nullable(String),
    user_id Nullable(String),
    user_principal_name String,
    display_name Nullable(String),
    last_activity_date Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    assigned_products Nullable(String),
    team_chat_message_count UInt32 DEFAULT 0,
    private_chat_message_count UInt32 DEFAULT 0,
    call_count UInt32 DEFAULT 0,
    meeting_count UInt32 DEFAULT 0,
    post_messages UInt32 DEFAULT 0,
    reply_messages UInt32 DEFAULT 0,
    urgent_messages UInt32 DEFAULT 0,
    meetings_organized_count UInt32 DEFAULT 0,
    meetings_attended_count UInt32 DEFAULT 0,
    ad_hoc_meetings_organized_count UInt32 DEFAULT 0,
    ad_hoc_meetings_attended_count UInt32 DEFAULT 0,
    scheduled_onetime_meetings_organized_count UInt32 DEFAULT 0,
    scheduled_onetime_meetings_attended_count UInt32 DEFAULT 0,
    scheduled_recurring_meetings_organized_count UInt32 DEFAULT 0,
    scheduled_recurring_meetings_attended_count UInt32 DEFAULT 0,
    audio_duration_seconds UInt32 DEFAULT 0,
    video_duration_seconds UInt32 DEFAULT 0,
    screen_share_duration_seconds UInt32 DEFAULT 0,
    has_other_action UInt8 DEFAULT 0,
    is_licensed UInt8 DEFAULT 0,
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

COPILOT_USAGE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    report_period String,
    user_principal_name String,
    display_name Nullable(String),
    last_activity_date Nullable(String),
    teams_copilot_last_activity_date Nullable(String),
    word_copilot_last_activity_date Nullable(String),
    excel_copilot_last_activity_date Nullable(String),
    powerpoint_copilot_last_activity_date Nullable(String),
    outlook_copilot_last_activity_date Nullable(String),
    onenote_copilot_last_activity_date Nullable(String),
    loop_copilot_last_activity_date Nullable(String),
    copilot_chat_last_activity_date Nullable(String),
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

OFFICE365_ACTIVE_USERS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    has_exchange_license UInt8 DEFAULT 0,
    has_onedrive_license UInt8 DEFAULT 0,
    has_sharepoint_license UInt8 DEFAULT 0,
    has_skype_license UInt8 DEFAULT 0,
    has_yammer_license UInt8 DEFAULT 0,
    has_teams_license UInt8 DEFAULT 0,
    exchange_last_activity_date Nullable(String),
    onedrive_last_activity_date Nullable(String),
    sharepoint_last_activity_date Nullable(String),
    skype_last_activity_date Nullable(String),
    yammer_last_activity_date Nullable(String),
    teams_last_activity_date Nullable(String),
    exchange_license_assign_date Nullable(String),
    onedrive_license_assign_date Nullable(String),
    sharepoint_license_assign_date Nullable(String),
    skype_license_assign_date Nullable(String),
    yammer_license_assign_date Nullable(String),
    teams_license_assign_date Nullable(String),
    assigned_products Nullable(String),
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_refresh_date)
"""

SHAREPOINT_ACTIVITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    last_activity_date Nullable(String),
    viewed_or_edited_file_count UInt32 DEFAULT 0,
    synced_file_count UInt32 DEFAULT 0,
    shared_internally_file_count UInt32 DEFAULT 0,
    shared_externally_file_count UInt32 DEFAULT 0,
    visited_page_count UInt32 DEFAULT 0,
    assigned_products Nullable(String),
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

ONEDRIVE_ACTIVITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    last_activity_date Nullable(String),
    viewed_or_edited_file_count UInt32 DEFAULT 0,
    synced_file_count UInt32 DEFAULT 0,
    shared_internally_file_count UInt32 DEFAULT 0,
    shared_externally_file_count UInt32 DEFAULT 0,
    assigned_products Nullable(String),
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

ONEDRIVE_USAGE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    site_url Nullable(String),
    owner_display_name Nullable(String),
    owner_principal_name String,
    is_deleted UInt8 DEFAULT 0,
    last_activity_date Nullable(String),
    file_count UInt32 DEFAULT 0,
    active_file_count UInt32 DEFAULT 0,
    storage_used_byte UInt64 DEFAULT 0,
    storage_allocated_byte UInt64 DEFAULT 0,
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (owner_principal_name, report_period, report_refresh_date)
"""

YAMMER_ACTIVITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    user_state Nullable(String),
    state_change_date Nullable(String),
    last_activity_date Nullable(String),
    posted_count UInt32 DEFAULT 0,
    read_count UInt32 DEFAULT 0,
    liked_count UInt32 DEFAULT 0,
    assigned_products Nullable(String),
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

M365_APPS_USAGE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    last_activation_date Nullable(String),
    windows_word UInt8 DEFAULT 0,
    windows_excel UInt8 DEFAULT 0,
    windows_powerpoint UInt8 DEFAULT 0,
    windows_onenote UInt8 DEFAULT 0,
    windows_outlook UInt8 DEFAULT 0,
    windows_teams UInt8 DEFAULT 0,
    mac_word UInt8 DEFAULT 0,
    mac_excel UInt8 DEFAULT 0,
    mac_powerpoint UInt8 DEFAULT 0,
    mac_onenote UInt8 DEFAULT 0,
    mac_outlook UInt8 DEFAULT 0,
    mac_teams UInt8 DEFAULT 0,
    mobile_word UInt8 DEFAULT 0,
    mobile_excel UInt8 DEFAULT 0,
    mobile_powerpoint UInt8 DEFAULT 0,
    mobile_onenote UInt8 DEFAULT 0,
    mobile_outlook UInt8 DEFAULT 0,
    mobile_teams UInt8 DEFAULT 0,
    web_word UInt8 DEFAULT 0,
    web_excel UInt8 DEFAULT 0,
    web_powerpoint UInt8 DEFAULT 0,
    web_onenote UInt8 DEFAULT 0,
    web_outlook UInt8 DEFAULT 0,
    web_teams UInt8 DEFAULT 0,
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

EMAIL_APP_USAGE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    last_activity_date Nullable(String),
    mail_for_mac UInt8 DEFAULT 0,
    outlook_for_mac UInt8 DEFAULT 0,
    outlook_for_windows UInt8 DEFAULT 0,
    outlook_for_mobile UInt8 DEFAULT 0,
    other_for_mobile UInt8 DEFAULT 0,
    outlook_for_web UInt8 DEFAULT 0,
    pop3_app UInt8 DEFAULT 0,
    imap4_app UInt8 DEFAULT 0,
    smtp_app UInt8 DEFAULT 0,
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

MAILBOX_USAGE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    created_date Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    issue_warning_quota_byte UInt64 DEFAULT 0,
    prohibit_send_quota_byte UInt64 DEFAULT 0,
    prohibit_send_receive_quota_byte UInt64 DEFAULT 0,
    storage_used_byte UInt64 DEFAULT 0,
    item_count UInt32 DEFAULT 0,
    deleted_item_count UInt32 DEFAULT 0,
    deleted_item_size_byte UInt64 DEFAULT 0,
    has_archive UInt8 DEFAULT 0,
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

SHAREPOINT_SITE_USAGE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    site_url String DEFAULT '',
    owner_display_name Nullable(String),
    owner_principal_name Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    last_activity_date Nullable(String),
    file_count UInt32 DEFAULT 0,
    active_file_count UInt32 DEFAULT 0,
    page_view_count UInt32 DEFAULT 0,
    visited_page_count UInt32 DEFAULT 0,
    anonymous_link_count UInt32 DEFAULT 0,
    company_link_count UInt32 DEFAULT 0,
    secure_link_for_guest_count UInt32 DEFAULT 0,
    secure_link_for_member_count UInt32 DEFAULT 0,
    storage_used_byte UInt64 DEFAULT 0,
    storage_allocated_byte UInt64 DEFAULT 0,
    root_web_template Nullable(String),
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (site_url, report_period, report_refresh_date)
"""

SKYPE_ACTIVITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    last_activity_date Nullable(String),
    total_peer_to_peer_session_count UInt32 DEFAULT 0,
    total_organized_conference_count UInt32 DEFAULT 0,
    total_participated_conference_count UInt32 DEFAULT 0,
    peer_to_peer_last_activity_date Nullable(String),
    organized_conference_last_activity_date Nullable(String),
    participated_conference_last_activity_date Nullable(String),
    peer_to_peer_im_count UInt32 DEFAULT 0,
    peer_to_peer_audio_count UInt32 DEFAULT 0,
    peer_to_peer_audio_minutes UInt32 DEFAULT 0,
    peer_to_peer_video_count UInt32 DEFAULT 0,
    peer_to_peer_video_minutes UInt32 DEFAULT 0,
    peer_to_peer_app_sharing_count UInt32 DEFAULT 0,
    peer_to_peer_file_transfer_count UInt32 DEFAULT 0,
    assigned_products Nullable(String),
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

SKYPE_DEVICE_USAGE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    last_activity_date Nullable(String),
    used_windows UInt8 DEFAULT 0,
    used_windows_phone UInt8 DEFAULT 0,
    used_android_phone UInt8 DEFAULT 0,
    used_iphone UInt8 DEFAULT 0,
    used_ipad UInt8 DEFAULT 0,
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

FORMS_ACTIVITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    user_principal_name String,
    display_name Nullable(String),
    is_deleted UInt8 DEFAULT 0,
    deleted_date Nullable(String),
    last_activity_date Nullable(String),
    form_count UInt32 DEFAULT 0,
    form_pro_count UInt32 DEFAULT 0,
    form_response_count UInt32 DEFAULT 0,
    form_view_count UInt32 DEFAULT 0,
    quiz_count UInt32 DEFAULT 0,
    quiz_response_count UInt32 DEFAULT 0,
    quiz_view_count UInt32 DEFAULT 0,
    assigned_products Nullable(String),
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (user_principal_name, report_period, report_refresh_date)
"""

GROUPS_ACTIVITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS {table_name} (
    report_refresh_date String,
    group_display_name Nullable(String),
    group_id String DEFAULT '',
    is_deleted UInt8 DEFAULT 0,
    owner_principal_name Nullable(String),
    last_activity_date Nullable(String),
    group_type Nullable(String),
    exchange_received_email_count UInt32 DEFAULT 0,
    exchange_mailbox_total_item_count UInt32 DEFAULT 0,
    exchange_mailbox_storage_used_byte UInt64 DEFAULT 0,
    sharepoint_active_file_count UInt32 DEFAULT 0,
    sharepoint_site_storage_used_byte UInt64 DEFAULT 0,
    sharepoint_total_file_count UInt32 DEFAULT 0,
    yammer_posted_message_count UInt32 DEFAULT 0,
    yammer_read_message_count UInt32 DEFAULT 0,
    yammer_liked_message_count UInt32 DEFAULT 0,
    external_member_count UInt32 DEFAULT 0,
    member_count UInt32 DEFAULT 0,
    report_period String,
    synced_at DateTime
) ENGINE = ReplacingMergeTree(synced_at)
ORDER BY (group_id, report_period, report_refresh_date)
"""


class M365ReportsStateExtensions:
    """
    Extensions for M365 Reports ETL state management.

    Wraps ClickHouse state manager and adds report-specific tables and methods.
    """

    def __init__(self, base_manager):
        """
        Initialize state extensions.

        Args:
            base_manager: ClickHouseStateManager instance
        """
        self.base_manager = base_manager
        self.client = base_manager.client

        # Load table prefix from environment
        load_dotenv()
        self.table_prefix = os.getenv('TABLE_PREFIX', '')
        if self.table_prefix:
            print(f"📋 Using table prefix: '{self.table_prefix}'")
        self._init_schema()
        logger.info("M365 Reports state extensions initialized")

    
    def _table(self, name: str) -> str:
        """Get table name with prefix from environment."""
        return f"{self.table_prefix}{name}"

    def _init_schema(self):
        """Create all report tables and remove unused ones."""
        logger.info("Creating M365 Reports tables...")

        # Execute schema for each table
        self.client.execute(EMAIL_ACTIVITY_TABLE_SQL.format(table_name=self._table('email_activity_reports')))
        self.client.execute(TEAMS_ACTIVITY_TABLE_SQL.format(table_name=self._table('teams_activity_reports')))
        self.client.execute(COPILOT_USAGE_TABLE_SQL.format(table_name=self._table('copilot_usage_reports')))
        self.client.execute(OFFICE365_ACTIVE_USERS_TABLE_SQL.format(table_name=self._table('office365_active_users')))
        self.client.execute(SHAREPOINT_ACTIVITY_TABLE_SQL.format(table_name=self._table('sharepoint_activity_reports')))
        self.client.execute(ONEDRIVE_ACTIVITY_TABLE_SQL.format(table_name=self._table('onedrive_activity_reports')))
        self.client.execute(ONEDRIVE_USAGE_TABLE_SQL.format(table_name=self._table('onedrive_usage_reports')))
        self.client.execute(YAMMER_ACTIVITY_TABLE_SQL.format(table_name=self._table('yammer_activity_reports')))
        self.client.execute(M365_APPS_USAGE_TABLE_SQL.format(table_name=self._table('m365_apps_usage_reports')))
        self.client.execute(EMAIL_APP_USAGE_TABLE_SQL.format(table_name=self._table('email_app_usage_reports')))
        self.client.execute(MAILBOX_USAGE_TABLE_SQL.format(table_name=self._table('mailbox_usage_reports')))
        self.client.execute(SHAREPOINT_SITE_USAGE_TABLE_SQL.format(table_name=self._table('sharepoint_site_usage_reports')))
        self.client.execute(GROUPS_ACTIVITY_TABLE_SQL.format(table_name=self._table('groups_activity_reports')))

        # Drop unused tables from core library
        logger.info("Removing unused tables from core library...")
        self._drop_unused_tables()

        logger.info("✅ All M365 Reports tables created")

    def _drop_unused_tables(self):
        """Drop tables that are not used by M365 Reports ETL."""
        unused_tables = [
            self._table('usage_metrics'),
            self._table('model_breakdown'),
            self._table('copilot_user_count_trend')  # Deprecated: aggregate data without user details
        ]

        for table in unused_tables:
            try:
                self.client.execute(f"DROP TABLE IF EXISTS {table}")
                logger.info(f"✅ Dropped unused table: {table}")
            except Exception as e:
                logger.warning(f"Failed to drop table {table}: {e}")

    def save_email_activity_batch(self, records: List[Dict]) -> int:
        """
        Save batch of email activity records.

        Uses ReplacingMergeTree for automatic deduplication.

        Args:
            records: List of normalized email activity records

        Returns:
            Number of records saved
        """
        if not records:
            logger.warning("No email activity records to save")
            return 0

        logger.info(f"Saving {len(records)} email activity records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('email_activity_reports')} (
                report_refresh_date, user_principal_name, display_name,
                is_deleted, deleted_date, last_activity_date,
                send_count, receive_count, read_count,
                meeting_created_count, meeting_interacted_count,
                assigned_products, report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} email activity records")
        return len(records)

    def save_teams_activity_batch(self, records: List[Dict]) -> int:
        """Save batch of Teams activity records."""
        if not records:
            logger.warning("No Teams activity records to save")
            return 0

        logger.info(f"Saving {len(records)} Teams activity records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('teams_activity_reports')} (
                report_refresh_date, tenant_display_name, user_id,
                user_principal_name, display_name, last_activity_date,
                is_deleted, deleted_date, assigned_products,
                team_chat_message_count, private_chat_message_count,
                call_count, meeting_count, post_messages, reply_messages,
                urgent_messages, meetings_organized_count, meetings_attended_count,
                ad_hoc_meetings_organized_count, ad_hoc_meetings_attended_count,
                scheduled_onetime_meetings_organized_count,
                scheduled_onetime_meetings_attended_count,
                scheduled_recurring_meetings_organized_count,
                scheduled_recurring_meetings_attended_count,
                audio_duration_seconds, video_duration_seconds,
                screen_share_duration_seconds, has_other_action,
                is_licensed, report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} Teams activity records")
        return len(records)

    def save_copilot_usage_batch(self, records: List[Dict]) -> int:
        """Save batch of Copilot usage records."""
        if not records:
            logger.warning("No Copilot usage records to save")
            return 0

        logger.info(f"Saving {len(records)} Copilot usage records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('copilot_usage_reports')} (
                report_refresh_date, report_period, user_principal_name,
                display_name, last_activity_date,
                teams_copilot_last_activity_date,
                word_copilot_last_activity_date,
                excel_copilot_last_activity_date,
                powerpoint_copilot_last_activity_date,
                outlook_copilot_last_activity_date,
                onenote_copilot_last_activity_date,
                loop_copilot_last_activity_date,
                copilot_chat_last_activity_date,
                synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} Copilot usage records")
        return len(records)

    def save_office365_active_users_batch(self, records: List[Dict]) -> int:
        """Save batch of Office 365 active users records."""
        if not records:
            logger.warning("No active users records to save")
            return 0

        logger.info(f"Saving {len(records)} active users records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('office365_active_users')} (
                report_refresh_date, user_principal_name, display_name,
                is_deleted, deleted_date,
                has_exchange_license, has_onedrive_license,
                has_sharepoint_license, has_skype_license,
                has_yammer_license, has_teams_license,
                exchange_last_activity_date, onedrive_last_activity_date,
                sharepoint_last_activity_date, skype_last_activity_date,
                yammer_last_activity_date, teams_last_activity_date,
                exchange_license_assign_date, onedrive_license_assign_date,
                sharepoint_license_assign_date, skype_license_assign_date,
                yammer_license_assign_date, teams_license_assign_date,
                assigned_products, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} active users records")
        return len(records)

    def save_sharepoint_activity_batch(self, records: List[Dict]) -> int:
        """
        Save batch of SharePoint activity records.

        Uses ReplacingMergeTree for automatic deduplication.

        Args:
            records: List of normalized SharePoint activity records

        Returns:
            Number of records saved
        """
        if not records:
            logger.warning("No SharePoint activity records to save")
            return 0

        logger.info(f"Saving {len(records)} SharePoint activity records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('sharepoint_activity_reports')} (
                report_refresh_date, user_principal_name, display_name,
                is_deleted, deleted_date, last_activity_date,
                viewed_or_edited_file_count, synced_file_count,
                shared_internally_file_count, shared_externally_file_count,
                visited_page_count, assigned_products, report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} SharePoint activity records")
        return len(records)

    def save_onedrive_activity_batch(self, records: List[Dict]) -> int:
        """
        Save batch of OneDrive activity records.

        Uses ReplacingMergeTree for automatic deduplication.

        Args:
            records: List of normalized OneDrive activity records

        Returns:
            Number of records saved
        """
        if not records:
            logger.warning("No OneDrive activity records to save")
            return 0

        logger.info(f"Saving {len(records)} OneDrive activity records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('onedrive_activity_reports')} (
                report_refresh_date, user_principal_name, display_name,
                is_deleted, deleted_date, last_activity_date,
                viewed_or_edited_file_count, synced_file_count,
                shared_internally_file_count, shared_externally_file_count,
                assigned_products, report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} OneDrive activity records")
        return len(records)

    def save_onedrive_usage_batch(self, records: List[Dict]) -> int:
        """
        Save batch of OneDrive usage records.

        Uses ReplacingMergeTree for automatic deduplication.

        Args:
            records: List of normalized OneDrive usage records

        Returns:
            Number of records saved
        """
        if not records:
            logger.warning("No OneDrive usage records to save")
            return 0

        logger.info(f"Saving {len(records)} OneDrive usage records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('onedrive_usage_reports')} (
                report_refresh_date, site_url, owner_display_name,
                owner_principal_name, is_deleted, last_activity_date,
                file_count, active_file_count,
                storage_used_byte, storage_allocated_byte,
                report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} OneDrive usage records")
        return len(records)

    def save_yammer_activity_batch(self, records: List[Dict]) -> int:
        """
        Save batch of Yammer activity records.

        Uses ReplacingMergeTree for automatic deduplication.

        Args:
            records: List of normalized Yammer activity records

        Returns:
            Number of records saved
        """
        if not records:
            logger.warning("No Yammer activity records to save")
            return 0

        logger.info(f"Saving {len(records)} Yammer activity records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('yammer_activity_reports')} (
                report_refresh_date, user_principal_name, display_name,
                user_state, state_change_date, last_activity_date,
                posted_count, read_count, liked_count,
                assigned_products, report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} Yammer activity records")
        return len(records)

    def save_m365_apps_usage_batch(self, records: List[Dict]) -> int:
        """
        Save batch of M365 Apps usage records.

        Uses ReplacingMergeTree for automatic deduplication.

        Args:
            records: List of normalized M365 Apps usage records

        Returns:
            Number of records saved
        """
        if not records:
            logger.warning("No M365 Apps usage records to save")
            return 0

        logger.info(f"Saving {len(records)} M365 Apps usage records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('m365_apps_usage_reports')} (
                report_refresh_date, user_principal_name, display_name,
                is_deleted, deleted_date, last_activation_date,
                windows_word, windows_excel, windows_powerpoint,
                windows_onenote, windows_outlook, windows_teams,
                mac_word, mac_excel, mac_powerpoint,
                mac_onenote, mac_outlook, mac_teams,
                mobile_word, mobile_excel, mobile_powerpoint,
                mobile_onenote, mobile_outlook, mobile_teams,
                web_word, web_excel, web_powerpoint,
                web_onenote, web_outlook, web_teams,
                report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} M365 Apps usage records")
        return len(records)

    def save_email_app_usage_batch(self, records: List[Dict]) -> int:
        """Save batch of email app usage records."""
        if not records:
            logger.warning("No email app usage records to save")
            return 0

        logger.info(f"Saving {len(records)} email app usage records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('email_app_usage_reports')} (
                report_refresh_date, user_principal_name, display_name,
                is_deleted, deleted_date, last_activity_date,
                mail_for_mac, outlook_for_mac, outlook_for_windows,
                outlook_for_mobile, other_for_mobile, outlook_for_web,
                pop3_app, imap4_app, smtp_app,
                report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} email app usage records")
        return len(records)

    def save_mailbox_usage_batch(self, records: List[Dict]) -> int:
        """Save batch of mailbox usage records."""
        if not records:
            logger.warning("No mailbox usage records to save")
            return 0

        logger.info(f"Saving {len(records)} mailbox usage records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('mailbox_usage_reports')} (
                report_refresh_date, user_principal_name, display_name,
                created_date, is_deleted, deleted_date,
                issue_warning_quota_byte, prohibit_send_quota_byte,
                prohibit_send_receive_quota_byte, storage_used_byte,
                item_count, deleted_item_count, deleted_item_size_byte,
                has_archive, report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} mailbox usage records")
        return len(records)

    def save_sharepoint_site_usage_batch(self, records: List[Dict]) -> int:
        """Save batch of SharePoint site usage records."""
        if not records:
            logger.warning("No SharePoint site usage records to save")
            return 0

        logger.info(f"Saving {len(records)} SharePoint site usage records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('sharepoint_site_usage_reports')} (
                report_refresh_date, site_url, owner_display_name,
                owner_principal_name, is_deleted, last_activity_date,
                file_count, active_file_count, page_view_count,
                visited_page_count, anonymous_link_count, company_link_count,
                secure_link_for_guest_count, secure_link_for_member_count,
                storage_used_byte, storage_allocated_byte,
                root_web_template, report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} SharePoint site usage records")
        return len(records)

    def save_skype_activity_batch(self, records: List[Dict]) -> int:
        """Save batch of Skype for Business activity records."""
        if not records:
            logger.warning("No Skype activity records to save")
            return 0

        logger.info(f"Saving {len(records)} Skype activity records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('skype_activity_reports')} (
                report_refresh_date, user_principal_name, display_name,
                is_deleted, deleted_date, last_activity_date,
                total_peer_to_peer_session_count, total_organized_conference_count,
                total_participated_conference_count,
                peer_to_peer_last_activity_date, organized_conference_last_activity_date,
                participated_conference_last_activity_date,
                peer_to_peer_im_count, peer_to_peer_audio_count,
                peer_to_peer_audio_minutes, peer_to_peer_video_count,
                peer_to_peer_video_minutes, peer_to_peer_app_sharing_count,
                peer_to_peer_file_transfer_count, assigned_products,
                report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} Skype activity records")
        return len(records)

    def save_skype_device_usage_batch(self, records: List[Dict]) -> int:
        """Save batch of Skype device usage records."""
        if not records:
            logger.warning("No Skype device usage records to save")
            return 0

        logger.info(f"Saving {len(records)} Skype device usage records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('skype_device_usage_reports')} (
                report_refresh_date, user_principal_name, display_name,
                last_activity_date, used_windows, used_windows_phone,
                used_android_phone, used_iphone, used_ipad,
                report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} Skype device usage records")
        return len(records)

    def save_forms_activity_batch(self, records: List[Dict]) -> int:
        """Save batch of Forms activity records."""
        if not records:
            logger.warning("No Forms activity records to save")
            return 0

        logger.info(f"Saving {len(records)} Forms activity records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('forms_activity_reports')} (
                report_refresh_date, user_principal_name, display_name,
                is_deleted, deleted_date, last_activity_date,
                form_count, form_pro_count, form_response_count,
                form_view_count, quiz_count, quiz_response_count,
                quiz_view_count, assigned_products,
                report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} Forms activity records")
        return len(records)

    def save_groups_activity_batch(self, records: List[Dict]) -> int:
        """Save batch of M365 Groups activity records."""
        if not records:
            logger.warning("No Groups activity records to save")
            return 0

        logger.info(f"Saving {len(records)} Groups activity records...")

        self.client.execute(
            f"""
            INSERT INTO {self._table('groups_activity_reports')} (
                report_refresh_date, group_display_name, group_id,
                is_deleted, owner_principal_name, last_activity_date,
                group_type, exchange_received_email_count,
                exchange_mailbox_total_item_count, exchange_mailbox_storage_used_byte,
                sharepoint_active_file_count, sharepoint_site_storage_used_byte,
                sharepoint_total_file_count, yammer_posted_message_count,
                yammer_read_message_count, yammer_liked_message_count,
                external_member_count, member_count,
                report_period, synced_at
            ) VALUES
            """,
            records
        )

        logger.info(f"✅ Saved {len(records)} Groups activity records")
        return len(records)

    def get_last_sync_date(self, report_type: str) -> str:
        """
        Get last successful sync date for a report type.

        Args:
            report_type: Report type ('email', 'teams', 'copilot', 'active-users')

        Returns:
            Last sync date as ISO string, or None if never synced
        """
        actor_type = f'm365_reports_{report_type}'

        result = self.client.execute(f"""
            SELECT last_successful_date
            FROM {self._table('etl_sync_state')}
            WHERE actor_type = %(actor_type)s AND actor_key = 'default'
            ORDER BY updated_at DESC
            LIMIT 1
        """, {'actor_type': actor_type})
        return result[0][0] if result else None

    def update_sync_date(self, report_type: str, date: str):
        """
        Update last successful sync date for a report type.

        Args:
            report_type: Report type ('email', 'teams', 'copilot', 'active-users')
            date: Sync date as ISO string (YYYY-MM-DD)
        """
        from datetime import datetime
        actor_type = f'm365_reports_{report_type}'
        updated_at = datetime.utcnow()

        self.client.execute(f"""
            INSERT INTO {self._table('etl_sync_state')} (
                actor_type, actor_key, last_successful_date, updated_at,
                cursor_token, window_start, window_end
            ) VALUES
        """, [{
            'actor_type': actor_type,
            'actor_key': 'default',
            'last_successful_date': date,
            'updated_at': updated_at,
            'cursor_token': None,
            'window_start': None,
            'window_end': None
        }])

        logger.info(f"✅ Updated sync state for {report_type}: {date}")

    def get_last_weekly_sync(self, report_type: str) -> str:
        """
        Get last successful weekly sync date (Sunday) for a report type.

        Args:
            report_type: Report type ('email', 'teams', 'copilot', 'active-users')

        Returns:
            Last synced Sunday as ISO string, or None if never synced
        """
        actor_type = f'm365_reports_{report_type}_weekly'

        result = self.client.execute(f"""
            SELECT last_successful_date
            FROM {self._table('etl_sync_state')}
            WHERE actor_type = %(actor_type)s AND actor_key = 'weekly'
            ORDER BY updated_at DESC
            LIMIT 1
        """, {'actor_type': actor_type})
        return result[0][0] if result else None

    def update_weekly_sync(self, report_type: str, sunday: str):
        """
        Update last successful weekly sync date (Sunday) for a report type.

        Args:
            report_type: Report type ('email', 'teams', 'copilot', 'active-users')
            sunday: Sunday date as ISO string (YYYY-MM-DD)
        """
        actor_type = f'm365_reports_{report_type}_weekly'
        updated_at = datetime.utcnow()

        self.client.execute(f"""
            INSERT INTO {self._table('etl_sync_state')} (
                actor_type, actor_key, last_successful_date, updated_at,
                cursor_token, window_start, window_end
            ) VALUES
        """, [{
            'actor_type': actor_type,
            'actor_key': 'weekly',
            'last_successful_date': sunday,
            'updated_at': updated_at,
            'cursor_token': None,
            'window_start': None,
            'window_end': None
        }])

        logger.info(f"✅ Updated weekly sync state for {report_type}: {sunday}")

    def __getattr__(self, name):
        """Delegate unknown attributes to base manager."""
        return getattr(self.base_manager, name)
