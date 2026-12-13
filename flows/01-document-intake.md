# Flow 1: Client document intake

**What it does:** clients email documents to one shared mailbox. The flow works out who sent them, names and files each attachment in the right client folder in SharePoint, ticks off the matching document request in PracticeHub, replies to the client with what is still missing, and tells the accountant when everything is in.

**Why it matters to a firm:** nobody spends the morning downloading attachments, renaming them and dragging them into folders, and clients get an immediate, accurate "we got it, here's what's left."

| | |
|---|---|
| Type | Automated cloud flow |
| Trigger | Office 365 Outlook: **When a new email arrives in a shared mailbox (V2)** |
| Connections | Office 365 Outlook, SharePoint, Microsoft Teams, PracticeHub (custom) |
| Runs as | A service account that has access to the `docs@` mailbox and Contribute on the Clients library |
| Simulator | `flow_document_intake()` in `simulator/run_demo.py` |

## Trigger settings

| Setting | Value |
|---|---|
| Original mailbox address | `docs@<your-tenant>.onmicrosoft.com` |
| Only with attachments | Yes |
| Include attachments | Yes |
| Folder | Inbox |
| Settings > Concurrency control | On, degree of parallelism 1 (keeps variable updates and file names predictable) |

## Steps

Wrap steps 2 to 7 in a **Scope** named `Try`. Add a second scope `Catch` whose *Configure run after* is "has failed" and "has timed out" (step 8).

| # | Action (connector) | Settings and expressions |
|---|---|---|
| 1 | **Initialize variable** x2 | `varFiled` (Array, empty), `varReview` (Array, empty) |
| 2 | **Match client by email** (PracticeHub) | Email: `triggerOutputs()?['body/from']` |
| 3 | **Condition** `Is known client` | `body('Match_client_by_email')?['matched']` is equal to `true` |
| 3a | *If no:* **Apply to each** attachment | Over `triggerOutputs()?['body/attachments']` |
| | &nbsp;&nbsp;**Create file** (SharePoint) | Site: Clients site. Folder: `/Shared Documents/Intake/Needs review`. Name: `concat(formatDateTime(utcNow(),'yyyyMMdd-HHmmss'),'_',items('Apply_to_each')?['name'])`. Content: `base64ToBinary(items('Apply_to_each')?['contentBytes'])` |
| | &nbsp;&nbsp;**Post message in a chat or channel** (Teams) | Post as Flow bot, in Channel, team *Cedarbrook*, channel *Intake*: "Unknown sender @{triggerOutputs()?['body/from']} sent files. Held in Needs review. Check before opening." |
| | &nbsp;&nbsp;**Terminate** | Status: Succeeded. **No reply is sent to an unknown sender**, so the firm never confirms a mailbox to a phisher. |
| 4 | *If yes:* **Apply to each** attachment | Over `triggerOutputs()?['body/attachments']`, concurrency 1 |
| 4a | **Classify document** (PracticeHub) | file_name: `items('Apply_to_each_2')?['name']`. subject: `triggerOutputs()?['body/subject']`. body_excerpt: `take(triggerOutputs()?['body/bodyPreview'],500)`. client_id: `body('Match_client_by_email')?['client']?['id']` |
| 4b | **Condition** `Needs review` | `or(equals(body('Classify_document')?['doc_type'],'Unclassified'), less(body('Classify_document')?['confidence'],0.6))` |
| | *If yes:* **Create file** | Folder: `concat('/Shared Documents/', body('Match_client_by_email')?['client']?['folder_path'], '/_Needs review')`, original name. Then **Append to array variable** `varReview` with the file name. |
| | *If no:* **Create file** | Folder: `concat('/Shared Documents/', body('Classify_document')?['target_folder'])`. Name: `body('Classify_document')?['suggested_file_name']`. SharePoint creates missing folders. |
| | &nbsp;&nbsp;**Update file properties** | Columns: ClientID, DocType, TaxYear (library columns, see `docs/tenant-setup.md`) |
| | &nbsp;&nbsp;**Condition** `Matches a request` | `not(empty(body('Classify_document')?['matched_request_id']))` |
| | &nbsp;&nbsp;&nbsp;&nbsp;**Mark document received** (PracticeHub) | request_id: `body('Classify_document')?['matched_request_id']`. file_name: `body('Create_file_2')?['Name']`. file_url: `concat('<site url>', body('Create_file_2')?['Path'])` |
| | &nbsp;&nbsp;**Append to array variable** `varFiled` | `concat(body('Classify_document')?['doc_type'],' (',body('Classify_document')?['tax_year'],')')` |
| 5 | **List document requests** (PracticeHub) | client_id: the matched client. status: `Requested` |
| 6 | **Send an email from a shared mailbox (V2)** (Outlook) | From `docs@`. To: the sender. Subject: "We received your documents". Body lists `varFiled`, `varReview` and the outstanding requests (use **Select** on step 5 to get descriptions, then `join(body('Select'),'<br>')`). Ends with "Please don't email Social Security or bank account numbers; use the secure portal." |
| 7 | **Condition** `All documents in` | `equals(length(body('List_document_requests')),0)`. If yes: **Post message in a chat or channel** as Flow bot to the engagement owner (Chat with Flow bot, recipient = owner email from **Get engagement**) |
| 8 | `Catch` scope: **Post message** to *Intake* | "Intake flow failed for @{triggerOutputs()?['body/from']}. Run: " plus the run link: `concat('https://make.powerautomate.com/environments/', workflow()?['tags']?['environmentName'], '/flows/', workflow()?['name'], '/runs/', workflow()?['run']?['name'])` |

## Name clashes

If a client sends two files that map to the same name, **Create file** can fail or add a new version, depending on library settings. Add a *Configure run after: has failed* branch that retries with `-2` before the extension. The simulator does the same.

## Test it

1. From a test mailbox listed as a client contact (seed: `maria.alvarez@mail.example`, replace with a mailbox you own), send `Scan_W2_2026.pdf` and `Coastal Bank 1099-INT 2026.pdf` to `docs@`.
2. Check: both files filed under `Clients/CL-1001 Maria Alvarez/<year>/...`, two requests closed (`GET /pm/document-requests?client_id=CL-1001`), a reply in the sender's inbox, and a Teams message to the accountant.
3. Send any file from an address that is not a client: it lands in `Intake/Needs review`, nobody gets a reply, and *Intake* gets an alert.

> For live testing, edit `contact_email` in `api/app/store.py` to mailboxes in your test tenant, or call `POST /admin/reset` after changing them.
