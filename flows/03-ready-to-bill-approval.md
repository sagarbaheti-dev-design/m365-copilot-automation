# Flow 3: Ready to bill, partner approval, invoice

**What it does:** when an accountant marks an engagement *Ready to bill* in PracticeHub, the flow builds a draft invoice from the unbilled time (or the fixed fee) in LedgerBill, asks the partner to approve it in Teams, then issues it and emails the client. A rejection voids the draft, puts the time back into work in progress, and tells the accountant why.

**Why it matters:** billing stops waiting for month-end, nothing goes to a client without a partner's yes, and the Approvals history is an audit trail.

| | |
|---|---|
| Type | Scheduled cloud flow (hourly, business hours). In production, swap for a PracticeHub webhook trigger. |
| Connections | PracticeHub, LedgerBill (custom), Approvals, Office 365 Outlook, Microsoft Teams |
| Simulator | `flow_ready_to_bill()`; `--reject EN-2006` shows the rejection path |

## Steps

| # | Action | Settings and expressions |
|---|---|---|
| 1 | **Recurrence** | Every 1 hour, at hours 8 to 18, weekdays, Eastern |
| 2 | **List engagements** (PracticeHub) | status: `Ready to bill` |
| 3 | **Apply to each** engagement | Concurrency 1, so one draft per engagement even if runs overlap |
| 3a | **Get engagement WIP** (LedgerBill) | engagement_id: `items('Apply_to_each')?['id']` |
| 3b | **Create draft invoice** (LedgerBill) | engagement_id: same. A 409 (draft already exists) is expected on a rerun: set *Configure run after* on the next step to also run on failure, and check `outputs('Create_draft_invoice')?['statusCode']` |
| 3c | **Get client** (PracticeHub) | client_id: `items('Apply_to_each')?['client_id']` |
| 3d | **Select** `Invoice lines` | From `body('Create_draft_invoice')?['lines']`, text mode: `concat('- ', item()?['description'], ': ', item()?['quantity'], ' x $', item()?['unit_price'], ' = $', item()?['amount'])` |
| 3e | **Start and wait for an approval** (Approvals) | Type: Approve/Reject, first to respond. Title: `concat('Invoice ', body('Create_draft_invoice')?['id'], ' for ', body('Get_client')?['name'])`. Assigned to: `body('Get_client')?['partner']`. Details (markdown): the lines, total, unbilled hours, budget hours, and the engagement owner. |
| 3f | **Condition** `Approved` | `outputs('Start_and_wait_for_an_approval')?['body/outcome']` is equal to `Approve` |
| | *If yes:* **Approve invoice** (LedgerBill) | approved_by: `first(outputs('Start_and_wait_for_an_approval')?['body/responses'])?['responder']?['email']`, terms_days: 30 |
| | &nbsp;&nbsp;**Send an email from a shared mailbox (V2)** | From `billing@`, to the client's contact email, subject `Invoice <id> from Cedarbrook CPA Group`, lines, total and due date. In production, attach the PDF the billing system renders. |
| | *If no:* **Reject invoice** (LedgerBill) | rejected_by: responder email. reason: `first(outputs('Start_and_wait_for_an_approval')?['body/responses'])?['comments']` |
| | &nbsp;&nbsp;**Post message in a chat or channel** | Flow bot to the engagement owner: the invoice number, client and the partner's reason |

## Design choices

- **Approvals connector, not a custom adaptive card.** It's simpler to maintain, works in Teams and Outlook, and every decision lands in the Approvals history with who, when and comments.
- **The flow never emails a client until the partner approves.** The draft sits in *Pending approval* in LedgerBill, so the billing admin can see it too.
- **Long waits are fine.** A cloud flow run can wait up to 30 days for an approval. Add a reminder after 2 days with a parallel branch (Delay 2 days, then a Teams nudge) if the firm wants one.
