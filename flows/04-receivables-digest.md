# Flow 4: Weekly receivables digest

**What it does:** every Monday morning it posts a short receivables summary to the *Billing* channel in Teams: open and overdue totals, an aging table, and the five oldest overdue invoices with client names.

| | |
|---|---|
| Type | Scheduled cloud flow |
| Trigger | **Recurrence**: weekly, Monday, 7:30 AM Eastern |
| Connections | LedgerBill (custom), Microsoft Teams |
| Simulator | `flow_overdue_digest()` |

## Steps

| # | Action | Settings and expressions |
|---|---|---|
| 1 | **Get receivables summary** (LedgerBill) | No acting user, so firm-wide |
| 2 | **Create HTML table** `Aging` | From `body('Get_receivables_summary')?['buckets']`, columns Bucket, Invoices, Amount |
| 3 | **Select** `Oldest` | From `body('Get_receivables_summary')?['oldest_overdue']`, text mode: `concat(item()?['client_name'], ': ', item()?['invoice_id'], ' $', item()?['balance'], ', ', item()?['days_overdue'], ' days overdue')` |
| 4 | **Post message in a chat or channel** (Teams) | Flow bot, channel *Billing*: "Receivables this week: @{body('Get_receivables_summary')?['overdue_count']} overdue, $@{body('Get_receivables_summary')?['overdue_total']} past due" + the table + `join(body('Oldest'),'<br>')` |

## Design note

The first version of this flow did the client-name lookups and the totals inside Power Automate (a Filter array per invoice and a running-total variable). It worked, but it was twelve steps of plumbing that a firm would struggle to maintain. Adding one summary endpoint to the API cut the flow to four steps. When the client controls the API, shaping its responses for the flow is usually the better trade, and it's worth raising in discovery.

Only totals and client names go to the channel; invoice PDFs and payment details stay in LedgerBill.
