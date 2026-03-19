"""
Normalizers for M365 Reports data.

Transform CSV records from Microsoft Graph Reports API
into database-ready dictionaries.
"""

import logging
from typing import List, Dict
from datetime import datetime

logger = logging.getLogger(__name__)


class M365ReportsNormalizer:
    """
    Normalizer for Microsoft 365 Reports data.

    Handles data type conversions, field mapping, and validation.
    """

    @staticmethod
    def normalize_email_activity(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize email activity report records.

        CSV Columns:
        - Report Refresh Date, User Principal Name, Display Name
        - Is Deleted, Deleted Date, Last Activity Date
        - Send Count, Receive Count, Read Count
        - Meeting Created Count, Meeting Interacted Count
        - Assigned Products, Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()
        empty_display_names = 0

        for row in csv_records:
            try:
                display_name_raw = row.get('Display Name', '').strip()
                if not display_name_raw:
                    empty_display_names += 1

                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': display_name_raw or None,
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'send_count': M365ReportsNormalizer._parse_int(row.get('Send Count', '0')),
                    'receive_count': M365ReportsNormalizer._parse_int(row.get('Receive Count', '0')),
                    'read_count': M365ReportsNormalizer._parse_int(row.get('Read Count', '0')),
                    'meeting_created_count': M365ReportsNormalizer._parse_int(row.get('Meeting Created Count', '0')),
                    'meeting_interacted_count': M365ReportsNormalizer._parse_int(row.get('Meeting Interacted Count', '0')),
                    'assigned_products': row.get('Assigned Products', '').strip() or None,
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize email activity record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} email activity records")
        if empty_display_names > 0:
            logger.warning(f"⚠️  {empty_display_names} records have empty Display Name ({empty_display_names*100//len(csv_records)}%)")
        return normalized

    @staticmethod
    def normalize_teams_activity(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize Teams activity report records.

        CSV Columns (34 total):
        - Report Refresh Date, Tenant Display Name, User Id, User Principal Name, Display Name
        - Last Activity Date, Is Deleted, Deleted Date, Assigned Products
        - Team/Private Chat Message Counts, Call/Meeting Counts
        - Post/Reply/Urgent Messages, Meetings Organized/Attended
        - Ad Hoc/Scheduled meeting breakdowns
        - Audio/Video/Screen Share Duration
        - Has Other Action, Is Licensed, Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'tenant_display_name': row.get('Tenant Display Name', '').strip() or None,
                    'user_id': row.get('User Id', '').strip() or None,
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    'assigned_products': row.get('Assigned Products', '').strip() or None,
                    'team_chat_message_count': M365ReportsNormalizer._parse_int(row.get('Team Chat Message Count', '0')),
                    'private_chat_message_count': M365ReportsNormalizer._parse_int(row.get('Private Chat Message Count', '0')),
                    'call_count': M365ReportsNormalizer._parse_int(row.get('Call Count', '0')),
                    'meeting_count': M365ReportsNormalizer._parse_int(row.get('Meeting Count', '0')),
                    'post_messages': M365ReportsNormalizer._parse_int(row.get('Post Messages', '0')),
                    'reply_messages': M365ReportsNormalizer._parse_int(row.get('Reply Messages', '0')),
                    'urgent_messages': M365ReportsNormalizer._parse_int(row.get('Urgent Messages', '0')),
                    'meetings_organized_count': M365ReportsNormalizer._parse_int(row.get('Meetings Organized Count', '0')),
                    'meetings_attended_count': M365ReportsNormalizer._parse_int(row.get('Meetings Attended Count', '0')),
                    'ad_hoc_meetings_organized_count': M365ReportsNormalizer._parse_int(row.get('Ad Hoc Meetings Organized Count', '0')),
                    'ad_hoc_meetings_attended_count': M365ReportsNormalizer._parse_int(row.get('Ad Hoc Meetings Attended Count', '0')),
                    'scheduled_onetime_meetings_organized_count': M365ReportsNormalizer._parse_int(row.get('Scheduled One-time Meetings Organized Count', '0')),
                    'scheduled_onetime_meetings_attended_count': M365ReportsNormalizer._parse_int(row.get('Scheduled One-time Meetings Attended Count', '0')),
                    'scheduled_recurring_meetings_organized_count': M365ReportsNormalizer._parse_int(row.get('Scheduled Recurring Meetings Organized Count', '0')),
                    'scheduled_recurring_meetings_attended_count': M365ReportsNormalizer._parse_int(row.get('Scheduled Recurring Meetings Attended Count', '0')),
                    'audio_duration_seconds': M365ReportsNormalizer._parse_int(row.get('Audio Duration In Seconds', '0')),
                    'video_duration_seconds': M365ReportsNormalizer._parse_int(row.get('Video Duration In Seconds', '0')),
                    'screen_share_duration_seconds': M365ReportsNormalizer._parse_int(row.get('Screen Share Duration In Seconds', '0')),
                    'has_other_action': M365ReportsNormalizer._parse_bool(row.get('Has Other Action', '')),
                    'is_licensed': M365ReportsNormalizer._parse_bool(row.get('Is Licensed', '')),
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize Teams activity record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} Teams activity records")
        return normalized

    @staticmethod
    def normalize_copilot_usage(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize Copilot usage report records.

        CSV Columns:
        - Report Refresh Date, Report Period
        - User Principal Name, Display Name, Last Activity Date
        - Last activity dates for each Copilot-enabled app (Teams, Word, Excel, etc.)

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                # Note: JSON-to-CSV converter creates "Power Point" and "One Note" with spaces
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'report_period': row.get('Report Period', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'teams_copilot_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Microsoft Teams Copilot Last Activity Date', '')),
                    'word_copilot_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Word Copilot Last Activity Date', '')),
                    'excel_copilot_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Excel Copilot Last Activity Date', '')),
                    'powerpoint_copilot_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Power Point Copilot Last Activity Date', '')),
                    'outlook_copilot_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Outlook Copilot Last Activity Date', '')),
                    'onenote_copilot_last_activity_date': M365ReportsNormalizer._parse_date(row.get('One Note Copilot Last Activity Date', '')),
                    'loop_copilot_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Loop Copilot Last Activity Date', '')),
                    'copilot_chat_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Copilot Chat Last Activity Date', '')),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize Copilot usage record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} Copilot usage records")
        return normalized

    @staticmethod
    def normalize_office365_active_users(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize Office 365 active users report records.

        CSV Columns (24 total):
        - Report Refresh Date, User Principal Name, Display Name
        - Is Deleted, Deleted Date
        - Has [Service] License flags (6 services)
        - [Service] Last Activity Date (6 services)
        - [Service] License Assign Date (6 services)
        - Assigned Products

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    # License flags
                    'has_exchange_license': M365ReportsNormalizer._parse_bool(row.get('Has Exchange License', '')),
                    'has_onedrive_license': M365ReportsNormalizer._parse_bool(row.get('Has OneDrive License', '')),
                    'has_sharepoint_license': M365ReportsNormalizer._parse_bool(row.get('Has SharePoint License', '')),
                    'has_skype_license': M365ReportsNormalizer._parse_bool(row.get('Has Skype For Business License', '')),
                    'has_yammer_license': M365ReportsNormalizer._parse_bool(row.get('Has Yammer License', '')),
                    'has_teams_license': M365ReportsNormalizer._parse_bool(row.get('Has Teams License', '')),
                    # Last activity dates
                    'exchange_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Exchange Last Activity Date', '')),
                    'onedrive_last_activity_date': M365ReportsNormalizer._parse_date(row.get('OneDrive Last Activity Date', '')),
                    'sharepoint_last_activity_date': M365ReportsNormalizer._parse_date(row.get('SharePoint Last Activity Date', '')),
                    'skype_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Skype For Business Last Activity Date', '')),
                    'yammer_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Yammer Last Activity Date', '')),
                    'teams_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Teams Last Activity Date', '')),
                    # License assign dates
                    'exchange_license_assign_date': M365ReportsNormalizer._parse_date(row.get('Exchange License Assign Date', '')),
                    'onedrive_license_assign_date': M365ReportsNormalizer._parse_date(row.get('OneDrive License Assign Date', '')),
                    'sharepoint_license_assign_date': M365ReportsNormalizer._parse_date(row.get('SharePoint License Assign Date', '')),
                    'skype_license_assign_date': M365ReportsNormalizer._parse_date(row.get('Skype For Business License Assign Date', '')),
                    'yammer_license_assign_date': M365ReportsNormalizer._parse_date(row.get('Yammer License Assign Date', '')),
                    'teams_license_assign_date': M365ReportsNormalizer._parse_date(row.get('Teams License Assign Date', '')),
                    'assigned_products': row.get('Assigned Products', '').strip() or None,
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize active users record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} active users records")
        return normalized

    @staticmethod
    def normalize_sharepoint_activity(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize SharePoint activity report records.

        CSV Columns:
        - Report Refresh Date, User Principal Name, Display Name
        - Is Deleted, Deleted Date, Last Activity Date
        - Viewed or Edited File Count, Synced File Count
        - Shared Internally File Count, Shared Externally File Count
        - Visited Page Count
        - Assigned Products, Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'viewed_or_edited_file_count': M365ReportsNormalizer._parse_int(row.get('Viewed Or Edited File Count', '0')),
                    'synced_file_count': M365ReportsNormalizer._parse_int(row.get('Synced File Count', '0')),
                    'shared_internally_file_count': M365ReportsNormalizer._parse_int(row.get('Shared Internally File Count', '0')),
                    'shared_externally_file_count': M365ReportsNormalizer._parse_int(row.get('Shared Externally File Count', '0')),
                    'visited_page_count': M365ReportsNormalizer._parse_int(row.get('Visited Page Count', '0')),
                    'assigned_products': row.get('Assigned Products', '').strip() or None,
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize SharePoint activity record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} SharePoint activity records")
        return normalized

    @staticmethod
    def normalize_onedrive_activity(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize OneDrive activity report records.

        CSV Columns:
        - Report Refresh Date, User Principal Name, Display Name
        - Is Deleted, Deleted Date, Last Activity Date
        - Viewed or Edited File Count, Synced File Count
        - Shared Internally File Count, Shared Externally File Count
        - Assigned Products, Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'viewed_or_edited_file_count': M365ReportsNormalizer._parse_int(row.get('Viewed Or Edited File Count', '0')),
                    'synced_file_count': M365ReportsNormalizer._parse_int(row.get('Synced File Count', '0')),
                    'shared_internally_file_count': M365ReportsNormalizer._parse_int(row.get('Shared Internally File Count', '0')),
                    'shared_externally_file_count': M365ReportsNormalizer._parse_int(row.get('Shared Externally File Count', '0')),
                    'assigned_products': row.get('Assigned Products', '').strip() or None,
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize OneDrive activity record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} OneDrive activity records")
        return normalized

    @staticmethod
    def normalize_onedrive_usage(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize OneDrive usage report records.

        CSV Columns:
        - Report Refresh Date, Site URL, Owner Display Name, Owner Principal Name
        - Is Deleted, Last Activity Date
        - File Count, Active File Count
        - Storage Used (Byte), Storage Allocated (Byte)
        - Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'site_url': row.get('Site URL', '').strip() or None,
                    'owner_display_name': row.get('Owner Display Name', '').strip() or None,
                    'owner_principal_name': row.get('Owner Principal Name', '').strip(),
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'file_count': M365ReportsNormalizer._parse_int(row.get('File Count', '0')),
                    'active_file_count': M365ReportsNormalizer._parse_int(row.get('Active File Count', '0')),
                    'storage_used_byte': M365ReportsNormalizer._parse_int(row.get('Storage Used (Byte)', '0')),
                    'storage_allocated_byte': M365ReportsNormalizer._parse_int(row.get('Storage Allocated (Byte)', '0')),
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize OneDrive usage record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} OneDrive usage records")
        return normalized

    @staticmethod
    def normalize_yammer_activity(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize Yammer activity report records.

        CSV Columns:
        - Report Refresh Date, User Principal Name, Display Name
        - User State, State Change Date
        - Last Activity Date
        - Posted Count, Read Count, Liked Count
        - Assigned Products, Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'user_state': row.get('User State', '').strip() or None,
                    'state_change_date': M365ReportsNormalizer._parse_date(row.get('State Change Date', '')),
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'posted_count': M365ReportsNormalizer._parse_int(row.get('Posted Count', '0')),
                    'read_count': M365ReportsNormalizer._parse_int(row.get('Read Count', '0')),
                    'liked_count': M365ReportsNormalizer._parse_int(row.get('Liked Count', '0')),
                    'assigned_products': row.get('Assigned Products', '').strip() or None,
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize Yammer activity record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} Yammer activity records")
        return normalized

    @staticmethod
    def normalize_m365_apps_usage(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize Microsoft 365 Apps usage report records.

        CSV Columns:
        - Report Refresh Date, User Principal Name, Display Name
        - Is Deleted, Deleted Date, Last Activation Date
        - App usage columns in format: "App (Platform)" e.g. "Word (Windows)", "Excel (Mac)"
        - Platforms: Windows, Mac, Mobile, Web
        - Apps: Word, Excel, PowerPoint, OneNote, Outlook, Teams
        - Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    'last_activation_date': M365ReportsNormalizer._parse_date(row.get('Last Activation Date', '')),
                    # Windows platform - note: API uses format "Word (Windows)" not "Windows Word"
                    'windows_word': M365ReportsNormalizer._parse_bool(row.get('Word (Windows)', '')),
                    'windows_excel': M365ReportsNormalizer._parse_bool(row.get('Excel (Windows)', '')),
                    'windows_powerpoint': M365ReportsNormalizer._parse_bool(row.get('PowerPoint (Windows)', '')),
                    'windows_onenote': M365ReportsNormalizer._parse_bool(row.get('OneNote (Windows)', '')),
                    'windows_outlook': M365ReportsNormalizer._parse_bool(row.get('Outlook (Windows)', '')),
                    'windows_teams': M365ReportsNormalizer._parse_bool(row.get('Teams (Windows)', '')),
                    # Mac platform - note: API uses format "Word (Mac)" not "Mac Word"
                    'mac_word': M365ReportsNormalizer._parse_bool(row.get('Word (Mac)', '')),
                    'mac_excel': M365ReportsNormalizer._parse_bool(row.get('Excel (Mac)', '')),
                    'mac_powerpoint': M365ReportsNormalizer._parse_bool(row.get('PowerPoint (Mac)', '')),
                    'mac_onenote': M365ReportsNormalizer._parse_bool(row.get('OneNote (Mac)', '')),
                    'mac_outlook': M365ReportsNormalizer._parse_bool(row.get('Outlook (Mac)', '')),
                    'mac_teams': M365ReportsNormalizer._parse_bool(row.get('Teams (Mac)', '')),
                    # Mobile platform - note: API uses format "Word (Mobile)" not "Mobile Word"
                    'mobile_word': M365ReportsNormalizer._parse_bool(row.get('Word (Mobile)', '')),
                    'mobile_excel': M365ReportsNormalizer._parse_bool(row.get('Excel (Mobile)', '')),
                    'mobile_powerpoint': M365ReportsNormalizer._parse_bool(row.get('PowerPoint (Mobile)', '')),
                    'mobile_onenote': M365ReportsNormalizer._parse_bool(row.get('OneNote (Mobile)', '')),
                    'mobile_outlook': M365ReportsNormalizer._parse_bool(row.get('Outlook (Mobile)', '')),
                    'mobile_teams': M365ReportsNormalizer._parse_bool(row.get('Teams (Mobile)', '')),
                    # Web platform - note: API uses format "Word (Web)" not "Web Word"
                    'web_word': M365ReportsNormalizer._parse_bool(row.get('Word (Web)', '')),
                    'web_excel': M365ReportsNormalizer._parse_bool(row.get('Excel (Web)', '')),
                    'web_powerpoint': M365ReportsNormalizer._parse_bool(row.get('PowerPoint (Web)', '')),
                    'web_onenote': M365ReportsNormalizer._parse_bool(row.get('OneNote (Web)', '')),
                    'web_outlook': M365ReportsNormalizer._parse_bool(row.get('Outlook (Web)', '')),
                    'web_teams': M365ReportsNormalizer._parse_bool(row.get('Teams (Web)', '')),
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize M365 Apps usage record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} M365 Apps usage records")
        return normalized

    @staticmethod
    def normalize_email_app_usage(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize email app usage report records.

        CSV Columns:
        - Report Refresh Date, User Principal Name, Display Name
        - Is Deleted, Deleted Date, Last Activity Date
        - Mail For Mac, Outlook For Mac, Outlook For Windows, Outlook For Mobile
        - Other For Mobile, Outlook For Web, POP3 App, IMAP4 App, SMTP App
        - Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                # Note: Microsoft API returns app versions (e.g., 'ProPlus', '19', '2016') instead of Yes/No
                # So we use _parse_app_usage which treats non-empty, non-"Undetermined" values as True
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'mail_for_mac': M365ReportsNormalizer._parse_app_usage(row.get('Mail For Mac', '')),
                    'outlook_for_mac': M365ReportsNormalizer._parse_app_usage(row.get('Outlook For Mac', '')),
                    'outlook_for_windows': M365ReportsNormalizer._parse_app_usage(row.get('Outlook For Windows', '')),
                    'outlook_for_mobile': M365ReportsNormalizer._parse_app_usage(row.get('Outlook For Mobile', '')),
                    'other_for_mobile': M365ReportsNormalizer._parse_app_usage(row.get('Other For Mobile', '')),
                    'outlook_for_web': M365ReportsNormalizer._parse_app_usage(row.get('Outlook For Web', '')),
                    'pop3_app': M365ReportsNormalizer._parse_app_usage(row.get('POP3 App', '')),
                    'imap4_app': M365ReportsNormalizer._parse_app_usage(row.get('IMAP4 App', '')),
                    'smtp_app': M365ReportsNormalizer._parse_app_usage(row.get('SMTP App', '')),
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize email app usage record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} email app usage records")
        return normalized

    @staticmethod
    def normalize_mailbox_usage(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize mailbox usage report records.

        CSV Columns:
        - Display Name, User Principal Name
        - Created Date, Is Deleted, Deleted Date
        - Issue Warning Quota, Prohibit Send Quota, Prohibit Send Receive Quota
        - Storage Used (Byte), Item Count
        - Deleted Item Count, Deleted Item Size (Byte)
        - Has Archive
        - Report Period, Report Refresh Date

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'created_date': M365ReportsNormalizer._parse_date(row.get('Created Date', '')),
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    'issue_warning_quota_byte': M365ReportsNormalizer._parse_int(row.get('Issue Warning Quota (Byte)', '0')),
                    'prohibit_send_quota_byte': M365ReportsNormalizer._parse_int(row.get('Prohibit Send Quota (Byte)', '0')),
                    'prohibit_send_receive_quota_byte': M365ReportsNormalizer._parse_int(row.get('Prohibit Send Receive Quota (Byte)', '0')),
                    'storage_used_byte': M365ReportsNormalizer._parse_int(row.get('Storage Used (Byte)', '0')),
                    'item_count': M365ReportsNormalizer._parse_int(row.get('Item Count', '0')),
                    'deleted_item_count': M365ReportsNormalizer._parse_int(row.get('Deleted Item Count', '0')),
                    'deleted_item_size_byte': M365ReportsNormalizer._parse_int(row.get('Deleted Item Size (Byte)', '0')),
                    'has_archive': M365ReportsNormalizer._parse_bool(row.get('Has Archive', '')),
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize mailbox usage record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} mailbox usage records")
        return normalized

    @staticmethod
    def normalize_sharepoint_site_usage(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize SharePoint site usage report records.

        CSV Columns:
        - Report Refresh Date, Site URL, Owner Display Name, Owner Principal Name
        - Is Deleted, Last Activity Date
        - File Count, Active File Count
        - Page View Count, Visited Page Count
        - Anonymous Link Count, Company Link Count, Secure Link For Guest Count, Secure Link For Member Count
        - Storage Used (Byte), Storage Allocated (Byte)
        - Root Web Template, Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'site_url': row.get('Site URL', '').strip(),
                    'owner_display_name': row.get('Owner Display Name', '').strip() or None,
                    'owner_principal_name': row.get('Owner Principal Name', '').strip() or None,
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'file_count': M365ReportsNormalizer._parse_int(row.get('File Count', '0')),
                    'active_file_count': M365ReportsNormalizer._parse_int(row.get('Active File Count', '0')),
                    'page_view_count': M365ReportsNormalizer._parse_int(row.get('Page View Count', '0')),
                    'visited_page_count': M365ReportsNormalizer._parse_int(row.get('Visited Page Count', '0')),
                    'anonymous_link_count': M365ReportsNormalizer._parse_int(row.get('Anonymous Link Count', '0')),
                    'company_link_count': M365ReportsNormalizer._parse_int(row.get('Company Link Count', '0')),
                    'secure_link_for_guest_count': M365ReportsNormalizer._parse_int(row.get('Secure Link For Guest Count', '0')),
                    'secure_link_for_member_count': M365ReportsNormalizer._parse_int(row.get('Secure Link For Member Count', '0')),
                    'storage_used_byte': M365ReportsNormalizer._parse_int(row.get('Storage Used (Byte)', '0')),
                    'storage_allocated_byte': M365ReportsNormalizer._parse_int(row.get('Storage Allocated (Byte)', '0')),
                    'root_web_template': row.get('Root Web Template', '').strip() or None,
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize SharePoint site usage record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} SharePoint site usage records")
        return normalized

    @staticmethod
    def normalize_skype_activity(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize Skype for Business activity report records.

        CSV Columns:
        - Report Refresh Date, User Principal Name, Display Name
        - Is Deleted, Deleted Date, Last Activity Date
        - Total Peer-to-peer Session Count, Total Organized Conference Count, Total Participated Conference Count
        - Peer-to-peer Last Activity Date, Organized Conference Last Activity Date, Participated Conference Last Activity Date
        - Peer-to-peer IM Count, Peer-to-peer Audio Count, Peer-to-peer Audio Minutes
        - Peer-to-peer Video Count, Peer-to-peer Video Minutes
        - Peer-to-peer App Sharing Count, Peer-to-peer File Transfer Count
        - Organized Conference IM Count, Organized Conference Audio/Video Count, etc.
        - Report Period, Assigned Products

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'total_peer_to_peer_session_count': M365ReportsNormalizer._parse_int(row.get('Total Peer-to-peer Session Count', '0')),
                    'total_organized_conference_count': M365ReportsNormalizer._parse_int(row.get('Total Organized Conference Count', '0')),
                    'total_participated_conference_count': M365ReportsNormalizer._parse_int(row.get('Total Participated Conference Count', '0')),
                    'peer_to_peer_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Peer-to-peer Last Activity Date', '')),
                    'organized_conference_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Organized Conference Last Activity Date', '')),
                    'participated_conference_last_activity_date': M365ReportsNormalizer._parse_date(row.get('Participated Conference Last Activity Date', '')),
                    'peer_to_peer_im_count': M365ReportsNormalizer._parse_int(row.get('Peer-to-peer IM Count', '0')),
                    'peer_to_peer_audio_count': M365ReportsNormalizer._parse_int(row.get('Peer-to-peer Audio Count', '0')),
                    'peer_to_peer_audio_minutes': M365ReportsNormalizer._parse_int(row.get('Peer-to-peer Audio Minutes', '0')),
                    'peer_to_peer_video_count': M365ReportsNormalizer._parse_int(row.get('Peer-to-peer Video Count', '0')),
                    'peer_to_peer_video_minutes': M365ReportsNormalizer._parse_int(row.get('Peer-to-peer Video Minutes', '0')),
                    'peer_to_peer_app_sharing_count': M365ReportsNormalizer._parse_int(row.get('Peer-to-peer App Sharing Count', '0')),
                    'peer_to_peer_file_transfer_count': M365ReportsNormalizer._parse_int(row.get('Peer-to-peer File Transfer Count', '0')),
                    'assigned_products': row.get('Assigned Products', '').strip() or None,
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize Skype activity record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} Skype activity records")
        return normalized

    @staticmethod
    def normalize_skype_device_usage(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize Skype for Business device usage report records.

        CSV Columns:
        - Report Refresh Date, User Principal Name, Display Name
        - Used Windows, Used Windows Phone, Used Android Phone, Used iPhone, Used iPad
        - Last Activity Date
        - Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'used_windows': M365ReportsNormalizer._parse_bool(row.get('Used Windows', '')),
                    'used_windows_phone': M365ReportsNormalizer._parse_bool(row.get('Used Windows Phone', '')),
                    'used_android_phone': M365ReportsNormalizer._parse_bool(row.get('Used Android Phone', '')),
                    'used_iphone': M365ReportsNormalizer._parse_bool(row.get('Used iPhone', '')),
                    'used_ipad': M365ReportsNormalizer._parse_bool(row.get('Used iPad', '')),
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize Skype device usage record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} Skype device usage records")
        return normalized

    @staticmethod
    def normalize_forms_activity(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize Microsoft Forms activity report records.

        CSV Columns:
        - Report Refresh Date, User Principal Name, Display Name
        - Is Deleted, Deleted Date, Last Activity Date
        - Form Count, Form Pro Count, Form Response Count, Form View Count
        - Quiz Count, Quiz Response Count, Quiz View Count
        - Assigned Products, Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'user_principal_name': row.get('User Principal Name', '').strip(),
                    'display_name': row.get('Display Name', '').strip() or None,
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'deleted_date': M365ReportsNormalizer._parse_date(row.get('Deleted Date', '')),
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'form_count': M365ReportsNormalizer._parse_int(row.get('Form Count', '0')),
                    'form_pro_count': M365ReportsNormalizer._parse_int(row.get('Form Pro Count', '0')),
                    'form_response_count': M365ReportsNormalizer._parse_int(row.get('Form Response Count', '0')),
                    'form_view_count': M365ReportsNormalizer._parse_int(row.get('Form View Count', '0')),
                    'quiz_count': M365ReportsNormalizer._parse_int(row.get('Quiz Count', '0')),
                    'quiz_response_count': M365ReportsNormalizer._parse_int(row.get('Quiz Response Count', '0')),
                    'quiz_view_count': M365ReportsNormalizer._parse_int(row.get('Quiz View Count', '0')),
                    'assigned_products': row.get('Assigned Products', '').strip() or None,
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize Forms activity record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} Forms activity records")
        return normalized

    @staticmethod
    def normalize_groups_activity(csv_records: List[Dict]) -> List[Dict]:
        """
        Normalize Microsoft 365 Groups activity report records.

        CSV Columns:
        - Report Refresh Date, Group Display Name, Group Id
        - Is Deleted, Owner Principal Name
        - Last Activity Date, Group Type
        - Exchange Received Email Count, Exchange Mailbox Total Item Count, Exchange Mailbox Storage Used (Byte)
        - SharePoint Active File Count, SharePoint Site Storage Used (Byte), SharePoint Total File Count
        - Yammer Posted Message Count, Yammer Read Message Count, Yammer Liked Message Count
        - External Member Count, Member Count
        - Report Period

        Args:
            csv_records: Raw CSV records as list of dictionaries

        Returns:
            Normalized records ready for database insertion
        """
        normalized = []
        synced_at = datetime.utcnow()

        for row in csv_records:
            try:
                normalized.append({
                    'report_refresh_date': row.get('Report Refresh Date', '').strip(),
                    'group_display_name': row.get('Group Display Name', '').strip() or None,
                    'group_id': row.get('Group Id', '').strip(),
                    'is_deleted': M365ReportsNormalizer._parse_bool(row.get('Is Deleted', '')),
                    'owner_principal_name': row.get('Owner Principal Name', '').strip() or None,
                    'last_activity_date': M365ReportsNormalizer._parse_date(row.get('Last Activity Date', '')),
                    'group_type': row.get('Group Type', '').strip() or None,
                    'exchange_received_email_count': M365ReportsNormalizer._parse_int(row.get('Exchange Received Email Count', '0')),
                    'exchange_mailbox_total_item_count': M365ReportsNormalizer._parse_int(row.get('Exchange Mailbox Total Item Count', '0')),
                    'exchange_mailbox_storage_used_byte': M365ReportsNormalizer._parse_int(row.get('Exchange Mailbox Storage Used (Byte)', '0')),
                    'sharepoint_active_file_count': M365ReportsNormalizer._parse_int(row.get('SharePoint Active File Count', '0')),
                    'sharepoint_site_storage_used_byte': M365ReportsNormalizer._parse_int(row.get('SharePoint Site Storage Used (Byte)', '0')),
                    'sharepoint_total_file_count': M365ReportsNormalizer._parse_int(row.get('SharePoint Total File Count', '0')),
                    'yammer_posted_message_count': M365ReportsNormalizer._parse_int(row.get('Yammer Posted Message Count', '0')),
                    'yammer_read_message_count': M365ReportsNormalizer._parse_int(row.get('Yammer Read Message Count', '0')),
                    'yammer_liked_message_count': M365ReportsNormalizer._parse_int(row.get('Yammer Liked Message Count', '0')),
                    'external_member_count': M365ReportsNormalizer._parse_int(row.get('External Member Count', '0')),
                    'member_count': M365ReportsNormalizer._parse_int(row.get('Member Count', '0')),
                    'report_period': row.get('Report Period', '').strip(),
                    'synced_at': synced_at
                })
            except Exception as e:
                logger.warning(f"Failed to normalize M365 Groups activity record: {e}")
                continue

        logger.info(f"Normalized {len(normalized)} M365 Groups activity records")
        return normalized

    @staticmethod
    def _parse_bool(value: str) -> bool:
        """Parse string to boolean."""
        if not value:
            return False
        return value.strip().lower() in ('true', '1', 'yes')

    @staticmethod
    def _parse_app_usage(value: str) -> bool:
        """
        Parse app usage value to boolean.

        Microsoft API returns app versions (e.g., 'ProPlus', '19', '2016', '19+ProPlus')
        OR 'Undetermined' for email app usage.

        Logic per Microsoft documentation:
        - 'Undetermined' = True (user IS using the app, but version cannot be determined)
        - Any other non-empty value (app version) = True (user is using the app)
        - Empty string = False (user did not use the app)

        'Undetermined' is commonly returned for:
        - Mobile apps (version not always available)
        - Web apps (no explicit version)
        - Older app versions

        Args:
            value: Raw value from API

        Returns:
            True if app was used (including 'Undetermined'), False otherwise
        """
        if not value:
            return False

        value_clean = value.strip()

        # Empty means no usage
        if not value_clean:
            return False

        # Any non-empty value (including "Undetermined") means usage
        return True

    @staticmethod
    def _parse_int(value: str) -> int:
        """Parse string to integer, return 0 if invalid."""
        if not value:
            return 0
        try:
            return int(value.strip())
        except (ValueError, AttributeError):
            return 0

    @staticmethod
    def _parse_date(value: str) -> str:
        """
        Parse and validate date string.

        Returns empty string if invalid/empty, otherwise returns the date as-is.
        """
        if not value or not value.strip():
            return ''
        return value.strip()
