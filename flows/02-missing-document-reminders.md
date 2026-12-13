# Flow 2: Missing document reminders

**What it does:** every weekday morning it finds document requests that have been open for two weeks, sends each client one polite reminder that lists everything still missing, logs the reminder in PracticeHub, and nudges the accountant to pick up the phone when emails aren't working.

| | |
|---|---|
| Type | Scheduled cloud flow |
| Trigger | **Recurrence**: every 1 day, weekdays only, 8:00 AM, time zone (UTC-05:00) Eastern |
| Connections | PracticeHub (custom), Office 365 Outlook, Microsoft Teams |
| Simulator | `flow_missing_document_reminders()` |

## Rules (kept in one Compose action so the firm can change them)

| Rule | Value |
|---|---|
| Remind after | 14 days open |
| Gap between reminders | 7 days |
| Escalate to a call after | 2 reminders |
| Skip a client who sent anything in the last | 2 days |

## Steps

| # | Action | Settings and expressions |
|---|---|---|
| 1 | **Compose** `Rules` | `{"remindAfter":14,"gapDays":7,"escalateAfter":2,"quietDays":2}` |
| 2 | **List document requests** (PracticeHub) | status: `Requested`, older_than_days: `outputs('Rules')?['remindAfter']` |
| 3 | **Filter array** `Due today` | From step 2. Advanced: `@or(equals(item()?['last_reminder_on'], null), lessOrEquals(item()?['last_reminder_on'], formatDateTime(addDays(utcNow(), mul(-1, outputs('Rules')?['gapDays'])), 'yyyy-MM-dd')))` |
| 4 | **Select** client IDs, then **Compose** `Clients` | Select map: `item()?['client_id']` (text mode). Compose: `union(body('Select'), body('Select'))` removes duplicates |
| 5 | **List document requests** `Recently received` | status: `Received` |
| 6 | **Apply to each** client in `outputs('Clients')` | |
| 6a | **Filter array** `Recent activity` | From step 5: `@and(equals(item()?['client_id'], items('Apply_to_each')), greaterOrEquals(item()?['received_on'], formatDateTime(addDays(utcNow(), mul(-1, outputs('Rules')?['quietDays'])), 'yyyy-MM-dd')))` |
| 6b | **Condition** | `greater(length(body('Recent_activity')), 0)`: if yes, do nothing (client is actively sending) |
| 6c | **Filter array** `This client's docs` | From `Due today`: `@equals(item()?['client_id'], items('Apply_to_each'))` |
| 6d | **Get client** (PracticeHub) | client_id: `items('Apply_to_each')` |
| 6e | **Send an email from a shared mailbox (V2)** | From `docs@`, to `body('Get_client')?['contact_email']`, subject "Reminder: documents we still need", body lists `description` of each doc (Select + join) |
| 6f | **Apply to each** doc → **Log reminder** (PracticeHub) | channel: `Email` |
| 6g | **Condition** `Escalate` | `greater(length(filter...reminder_count >= escalateAfter), 0)`, written as a Filter array on `This client's docs` with `@greaterOrEquals(item()?['reminder_count'], outputs('Rules')?['escalateAfter'])` and a length check. If yes: **Post message in a chat or channel** as Flow bot to `body('Get_client')?['assigned_staff']`: "A call may work better than another email." |

## Notes

- The reminder email has no attachments and no links, so it's hard to imitate in a phishing attempt and safe to send unattended.
- During tax season, firms often want reminders paused for a client on extension. Add a `Do not remind` flag in PracticeHub and filter on it in step 3.
