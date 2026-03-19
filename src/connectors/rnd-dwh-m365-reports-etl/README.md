# M365 Reports ETL

ETL pipeline for Microsoft 365 aggregated reports from Microsoft Graph Reports API.

## Overview

This ETL collects **aggregated metrics** from Microsoft 365 for productivity analytics, license optimization, and Copilot ROI tracking.

### Report Types

#### Core Activity (9 reports)
1. **Email Activity** - Send/receive counts, meeting interactions
2. **Teams Activity** - Chats, calls, meetings, screen share duration
3. **Copilot Usage** - Last activity dates per Copilot-enabled app (BETA)
4. **Office 365 Active Users** - License assignments and service activity
5. **SharePoint Activity** - File views/edits, syncs, shares, page visits
6. **OneDrive Activity** - File views/edits, syncs, shares per user
7. **OneDrive Usage** - Storage usage, file counts per user account
8. **Yammer Activity** - Posts, reads, likes in Yammer social network
9. **M365 Apps Usage** - Office apps usage across Windows, Mac, Mobile, Web

#### Extended Reports (4 reports)
10. **Email App Usage** - Which email clients users are using (Outlook, Mac Mail, IMAP, POP3, etc.)
11. **Mailbox Usage** - Mailbox storage, quotas, item counts, deleted items
12. **SharePoint Sites** - Site-level metrics (storage, files, page views)
13. **M365 Groups** - Group activity (Exchange, SharePoint, Yammer per group)

### Key Differences from M365 Email ETL

| Aspect | M365 Email ETL | M365 Reports ETL |
|--------|----------------|------------------|
| **Data Type** | Transactional (individual emails) | Aggregated (metrics per user) |
| **API** | Mail API | Reports API |
| **Response** | JSON with pagination | CSV via 302 redirect |
| **Permissions** | `Mail.Read` | `Reports.Read.All` |
| **Use Case** | Email forensics | Productivity dashboards |

## Sync Modes

### 🔄 Incremental Sync (Recommended)

Syncs **only missing dates** from last successful sync to today:

```bash
python -m etl.cli sync --incremental
```

**How it works:**
1. Checks `sync_state` table for last sync date
2. If never synced: fetches last 7 days (period D7)
3. If previously synced: fetches each missing date from last sync to today
4. Updates `sync_state` after each successful date

**Use case:** Daily automation with cron/Airflow

### 📅 Date Sync

Syncs **specific date** only:

```bash
python -m etl.cli sync --date 2026-02-10
```

**Use case:** Backfilling historical data, fixing missing dates

### 📊 Period Sync

Syncs **last N days** (full sync, may include duplicates):

```bash
python -m etl.cli sync --period D7   # Last 7 days
python -m etl.cli sync --period D30  # Last 30 days
python -m etl.cli sync --period D90  # Last 90 days
python -m etl.cli sync --period D180 # Last 180 days
```

**Use case:** Initial setup, full refresh

---

## Quick Start

### 1. Prerequisites

- Python 3.11+
- Microsoft 365 tenant with admin access
- Azure App Registration with `Reports.Read.All` permission

### 2. Installation

```bash
# Clone repository
git clone <repo-url>
cd rnd-dwh-m365-reports-etl

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env
```

### 3. Configuration

#### Development (Bearer Token)

For quick testing with Graph Explorer:

```bash
# .env
M365_AUTH_METHOD=token
M365_ACCESS_TOKEN=your_token_from_graph_explorer

# ClickHouse connection
CLICKHOUSE_HOST=localhost
CLICKHOUSE_PORT=9000
CLICKHOUSE_DATABASE=analytics
CLICKHOUSE_USER=etl
CLICKHOUSE_PASSWORD=etlpass
```

Get token from [Microsoft Graph Explorer](https://developer.microsoft.com/en-us/graph/graph-explorer) with `Reports.Read.All` permission.

#### Production (Certificate)

For automated production use:

```bash
# .env
M365_AUTH_METHOD=certificate
M365_TENANT_ID=your-tenant-id
M365_CLIENT_ID=your-client-id
M365_CERT_THUMBPRINT=your-cert-thumbprint
M365_CERT_PATH=/path/to/privkey.pem

# ClickHouse connection
CLICKHOUSE_HOST=localhost
CLICKHOUSE_PORT=9000
CLICKHOUSE_DATABASE=analytics
CLICKHOUSE_USER=etl
CLICKHOUSE_PASSWORD=etlpass
```

See [Certificate Setup](#certificate-setup) below.

### 4. Run ETL

```bash
# ⭐ RECOMMENDED: Incremental sync (for daily automation)
python -m etl.cli sync --incremental

# Sync specific date
python -m etl.cli sync --date 2026-02-10

# Full sync for last 7 days (default)
python -m etl.cli sync --period D7

# Sync specific report type
python -m etl.cli sync --report-type email --incremental
python -m etl.cli sync --report-type teams --date 2026-02-10
python -m etl.cli sync --report-type copilot --period D30
python -m etl.cli sync --report-type active-users --incremental
python -m etl.cli sync --report-type sharepoint --incremental
python -m etl.cli sync --report-type onedrive-activity --incremental
python -m etl.cli sync --report-type onedrive-usage --period D7
python -m etl.cli sync --report-type yammer --incremental
python -m etl.cli sync --report-type m365-apps --period D30

# Test connection
python -m etl.cli test
```

## Certificate Setup

### 3. Configure .env

```bash
M365_AUTH_METHOD=certificate
M365_TENANT_ID=<from step 2>
M365_CLIENT_ID=<from step 2>
M365_CERT_THUMBPRINT=<from step 1>
M365_CERT_PATH=./privkey.pem
```

**Security:** Set `chmod 600 privkey.pem` to protect private key.

## Database Schema

### ClickHouse

All data is stored in ClickHouse with the following tables:

**Core Activity Tables:**
- `m365_email_activity_reports`
- `m365_teams_activity_reports`
- `m365_copilot_usage_reports`
- `m365_office365_active_users`
- `m365_sharepoint_activity_reports`
- `m365_onedrive_activity_reports`
- `m365_onedrive_usage_reports`
- `m365_yammer_activity_reports`
- `m365_m365_apps_usage_reports`

**Extended Tables:**
- `m365_email_app_usage_reports`
- `m365_mailbox_usage_reports`
- `m365_sharepoint_site_usage_reports`
- `m365_groups_activity_reports`

**System:**
- `m365_etl_sync_state` (tracks incremental sync progress)

Tables use `ReplacingMergeTree` engine for automatic deduplication based on unique keys.

Configure ClickHouse credentials in `.env` file (see Configuration section).

## API Limitations & Performance

### CSV Format (Our Implementation)

✅ **No row limits** - Returns all users in tenant (tested with 10,000+ users)
✅ **No pagination** - Complete report in single HTTP response
✅ **Fast downloads** - Pre-authenticated 302 redirect (1-5 seconds per report)
✅ **Tenant-agnostic** - Works with any Microsoft 365 tenant size

**File sizes (typical):**
- Email Activity: ~100-200 KB
- Teams Activity: ~200-500 KB (34 columns)
- Copilot Usage: ~50-100 KB
- Active Users: ~150-300 KB (24 columns)
- SharePoint Activity: ~100-250 KB
- OneDrive Activity: ~100-250 KB
- OneDrive Usage: ~150-300 KB
- Yammer Activity: ~50-150 KB
- M365 Apps Usage: ~200-400 KB (30+ columns)

### Incremental Sync Efficiency

**Initial sync (--period D7):**
- 13 reports × 1 API call = 13 API calls
- Total data: ~2.5-3 MB
- Time: ~20-40 seconds

**Daily incremental (--incremental):**
- Only fetches missing dates since last sync
- 13 reports × 1 date × 1 API call = 13 API calls per day
- Prevents duplicate data storage

**Example timeline:**
```
Day 1: Initial sync (D7)    → 7 days of data
Day 2: Incremental sync     → Only Feb 12 added
Day 3: Incremental sync     → Only Feb 13 added
Day 4: Skipped              → No sync
Day 5: Incremental sync     → Feb 14 + Feb 15 added (catches up)
```

---

## Usage Examples

### Query Email Activity

```sql
-- Top 10 email senders (ClickHouse)
SELECT user_principal_name, display_name, send_count, receive_count
FROM m365_email_activity_reports
WHERE report_period = '7'
ORDER BY send_count DESC
LIMIT 10;
```

### Query Teams Activity

```sql
-- Most active Teams users (ClickHouse)
SELECT user_principal_name, meeting_count, team_chat_message_count
FROM m365_teams_activity_reports
WHERE report_period = '7'
ORDER BY meeting_count DESC
LIMIT 10;
```

### Query Copilot Usage

```sql
-- Users with Copilot activity (ClickHouse)
SELECT user_principal_name,
       teams_copilot_last_activity_date,
       word_copilot_last_activity_date,
       excel_copilot_last_activity_date
FROM m365_copilot_usage_reports
WHERE last_activity_date != ''
ORDER BY last_activity_date DESC;
```

### Query SharePoint Activity

```sql
-- Top 10 SharePoint users by file activity (ClickHouse)
SELECT user_principal_name, display_name,
       viewed_or_edited_file_count,
       synced_file_count,
       shared_internally_file_count + shared_externally_file_count as total_shares,
       visited_page_count
FROM m365_sharepoint_activity_reports
WHERE report_period = '7'
ORDER BY viewed_or_edited_file_count DESC
LIMIT 10;
```

### Query OneDrive Activity

```sql
-- Most active OneDrive users (ClickHouse)
SELECT user_principal_name, display_name,
       viewed_or_edited_file_count,
       synced_file_count,
       shared_internally_file_count + shared_externally_file_count as total_shares
FROM m365_onedrive_activity_reports
WHERE report_period = '7'
ORDER BY viewed_or_edited_file_count DESC
LIMIT 10;
```

### Query OneDrive Storage Usage

```sql
-- Top 10 storage consumers (ClickHouse)
SELECT owner_principal_name, owner_display_name,
       file_count,
       active_file_count,
       round(storage_used_byte / 1024 / 1024 / 1024, 2) as storage_used_gb,
       round(storage_allocated_byte / 1024 / 1024 / 1024, 2) as storage_allocated_gb,
       round((storage_used_byte / storage_allocated_byte) * 100, 2) as usage_percent
FROM m365_onedrive_usage_reports
WHERE report_period = '7' AND storage_allocated_byte > 0
ORDER BY storage_used_byte DESC
LIMIT 10;
```

### Query Yammer Activity

```sql
-- Most active Yammer users (ClickHouse)
SELECT user_principal_name, display_name,
       posted_count,
       read_count,
       liked_count,
       last_activity_date
FROM m365_yammer_activity_reports
WHERE report_period = '7'
ORDER BY posted_count DESC
LIMIT 10;
```

### Query M365 Apps Usage

```sql
-- Office apps usage by platform (ClickHouse)
SELECT user_principal_name, display_name,
       -- Windows apps
       if(windows_word = 1, 'Word', '') as win_word,
       if(windows_excel = 1, 'Excel', '') as win_excel,
       if(windows_powerpoint = 1, 'PowerPoint', '') as win_ppt,
       -- Mac apps
       if(mac_word = 1, 'Word', '') as mac_word,
       if(mac_excel = 1, 'Excel', '') as mac_excel,
       -- Mobile apps
       if(mobile_outlook = 1, 'Outlook', '') as mobile_outlook,
       -- Web apps
       if(web_teams = 1, 'Teams', '') as web_teams,
       last_activation_date
FROM m365_m365_apps_usage_reports
WHERE report_period = '7'
ORDER BY last_activation_date DESC
LIMIT 10;
```

### Query License Optimization

```sql
-- Users with licenses but no activity (last 30 days) (ClickHouse)
SELECT user_principal_name,
       has_teams_license,
       teams_last_activity_date
FROM m365_office365_active_users
WHERE has_teams_license = 1
  AND (teams_last_activity_date = '' OR teams_last_activity_date < toString(today() - INTERVAL 30 DAY));
```

## Docker Support

### Build and Run

```bash
# Build image
docker-compose build

# Run sync (all reports)
docker-compose run --rm etl sync --report-type all --period D7

# Run specific report
docker-compose run --rm etl sync --report-type teams --period D7

# Test connection
docker-compose run --rm etl test
```

### Persistent Data

ClickHouse connection configured via environment variables in `.env` file.

## Troubleshooting

### "Missing required environment variable"

Ensure `.env` file exists and all required variables are set based on your auth method.

### "Failed to acquire token"

- **Bearer token:** Token may be expired (1 hour lifetime). Get new token from Graph Explorer.
- **Certificate:** Check thumbprint matches uploaded certificate, private key file exists and is readable.

### "403 Forbidden"

Ensure Azure App has `Reports.Read.All` permission with admin consent granted.

### "Copilot report returns empty"

Copilot usage report is BETA and may not be available in all tenants. Check your M365 license includes Copilot.

### CSV Parsing Errors

Some CSV columns may vary by tenant. Check logs for column name mismatches and update normalizer if needed.

## API Reference

### Microsoft Graph Reports API

All reports use the same pattern:

```
GET https://graph.microsoft.com/v1.0/reports/get{ReportName}(period='{period}')
```

**Periods:** `D7` (7 days), `D30` (30 days), `D90` (90 days), `D180` (180 days)

**Response:** 302 redirect to pre-authenticated CSV download URL

### Reports (13 total)

**Core Reports:**
1. **Email Activity:** `/reports/getEmailActivityUserDetail(period='D7')`
2. **Teams Activity:** `/reports/getTeamsUserActivityUserDetail(period='D7')`
3. **Copilot Usage:** `/beta/reports/getMicrosoft365CopilotUsageUserDetail(period='D7')` (BETA)
4. **Active Users:** `/reports/getOffice365ActiveUserDetail(period='D7')`
5. **SharePoint Activity:** `/reports/getSharePointActivityUserDetail(period='D7')`
6. **OneDrive Activity:** `/reports/getOneDriveActivityUserDetail(period='D7')`
7. **OneDrive Usage:** `/reports/getOneDriveUsageAccountDetail(period='D7')`
8. **Yammer Activity:** `/reports/getYammerActivityUserDetail(period='D7')`
9. **M365 Apps Usage:** `/reports/getM365AppUserDetail(period='D7')`

**Extended Reports:**
10. **Email App Usage:** `/reports/getEmailAppUsageUserDetail(period='D7')`
11. **Mailbox Usage:** `/reports/getMailboxUsageDetail(period='D7')`
12. **SharePoint Sites:** `/reports/getSharePointSiteUsageDetail(period='D7')`
13. **Groups Activity:** `/reports/getOffice365GroupsActivityDetail(period='D7')`

## Architecture

```
M365 Reports ETL
├── etl/
│   ├── cli.py              # Main entry point
│   ├── provider.py         # Graph API client (CSV parsing)
│   ├── normalizer.py       # CSV → database transformations
│   └── state_extensions.py # Database schemas & batch inserts
├── core/
│   ├── client/
│   │   ├── http_client.py       # HTTP client with retry/rate limiting
│   │   └── components/
│   │       └── auth.py          # Auth strategies (Bearer + Certificate)
│   └── state/
│       └── clickhouse_manager.py # ClickHouse storage
├── requirements.txt
├── .env.example
└── README.md
```

## Development

### Running Tests

```bash
# Test connection
python -m etl.cli test

# Test single report sync
python -m etl.cli sync --report-type email --period D7
```

### Adding New Reports

1. Add fetcher method to `provider.py`
2. Add normalizer method to `normalizer.py`
3. Add table schema to `state_extensions.py`
4. Add batch save method to `state_extensions.py`
5. Update CLI in `cli.py` to call new methods

## License

Internal use only.

## Support

For issues or questions, contact the Data Engineering team.
