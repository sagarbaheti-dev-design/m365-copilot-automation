# Security and permissions

A small accounting firm's first question about automation is "who can see client files?" These are the choices this design makes and why.

## Identity and access

| Layer | Choice | Why |
|---|---|---|
| Agent sign-in | Copilot Studio *Authenticate with Microsoft*, sign-in required, published only to the staff group | No anonymous access; the agent knows who is asking |
| SharePoint knowledge | Retrieved as the signed-in user | The agent can only quote files the person could open anyway |
| Client folders | One security group per client team (or per client for sensitive clients); folder permissions break inheritance at the client folder | Staff see only their clients; partner and billing admin are in every group |
| API calls from the agent | `X-Acting-User` set from `System.User.PrincipalName`; the API scopes every read and write to that user and writes it to the audit trail | Same "only my clients" rule in PracticeHub and LedgerBill as in SharePoint |
| API calls from scheduled flows | No acting user, full access, run under a dedicated service account | Flows need the whole book; the account is not a person's |

### What would change in production

The demo trusts `X-Acting-User` because the API key is shared by one connector. In production, switch both connectors to **OAuth 2.0 with Microsoft Entra ID**: register the API in Entra, have the connector request a token for the signed-in user, and let the API read the user from the validated token. Then nobody can claim to be someone else by changing a header. Scheduled flows would use their own app identity with a separate scope.

## Secrets

- The API key is entered once when the **connection** is created. It never appears in a flow definition, a topic, or source control.
- `DEMO_API_KEY` is read from the environment. The default `local-dev-key` is only for local runs.
- Rotate the key by updating the connection; no flow changes needed.

## Data loss prevention

Create a DLP policy for the environment:

| Group | Connectors |
|---|---|
| Business | SharePoint, Office 365 Outlook, Microsoft Teams, Approvals, PracticeHub, LedgerBill |
| Blocked | Consumer email and storage connectors (Gmail, Dropbox, personal OneDrive), social media, HTTP with anonymous auth |

Business and non-business data can't mix in one flow, so a flow can't copy client files out to a personal account.

## What the automations will and won't do

| Will | Won't |
|---|---|
| Reply to a known client with document names received and still missing | Reply to unknown senders (could be phishing) |
| Hold unknown-sender files in *Intake/Needs review* | Open, move or forward those files |
| Email reminders with no attachments and no links | Email returns, SSNs or bank details |
| Draft invoices | Send an invoice without partner approval |
| Let the agent create a document request or send a reminder | Let the agent do either without the user confirming |
| Let the agent read billing status | Let the agent approve, reject or change invoices or payments |

## Sensitive data

- The intake reply and the agent both tell users not to send SSNs or bank numbers by email or chat, and point to the secure portal.
- The agent instructions forbid repeating or storing those values.
- Microsoft Purview sensitivity labels and a DLP rule for U.S. SSNs on the Clients library are recommended for a live firm (outside this demo).

## Audit

- Every API write records time, acting user, action and target (`GET /admin/audit`).
- Approvals history shows who approved or rejected each invoice and why.
- Flow run history shows every intake decision, with the Catch scope posting failures and a run link to Teams.

## Demo data

All names, firms, emails and amounts are fictional. Emails use the reserved `.example` domain so nothing can reach a real mailbox. No real client or employer data is used anywhere in this repository.
