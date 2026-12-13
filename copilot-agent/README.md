# Copilot Studio agent: Cedarbrook Assistant

A staff-facing agent in Teams and Microsoft 365 Copilot. It answers firm-policy questions from the firm's own documents, answers client-status questions from PracticeHub and LedgerBill through the custom connectors, and can do two small things for staff (ask a client for a document, send a reminder) after they confirm.

It is built to show what a small firm cares about most: **answers only from the firm's sources, each person sees only their clients, and nothing goes to a client without a human yes.**

## At a glance

| | |
|---|---|
| Audience | Firm staff only (not clients) |
| Channels | Microsoft Teams, Microsoft 365 Copilot |
| Authentication | Authenticate with Microsoft (Entra ID); require sign-in |
| Orchestration | Generative orchestration on |
| General knowledge / web search | Off. The agent answers only from the sources below. |
| Instructions | [`instructions.md`](instructions.md) |
| Test script | [`test-cases.md`](test-cases.md) |

## Knowledge sources

| Source | What's in it | Why |
|---|---|---|
| SharePoint: *Firm Knowledge* library | The five documents in [`knowledge/`](knowledge) (handbook and checklists, data-handling policy, billing policy, filing calendar, naming guide) | "What do we need from a new S-corp client?", "Can I email a return to a client?" |
| SharePoint: *Clients* library | The client folders the intake flow fills | "Did the Okafors send their brokerage form?" with a link to the file |

SharePoint knowledge is retrieved **as the signed-in user**, so the agent can only quote files that person can already open. Client folders inherit permissions from per-client-group access, see [`../docs/security.md`](../docs/security.md).

## Tools (actions)

Add the two custom connectors as tools. For **every** tool:

- **Inputs > X-Acting-User > Fill using: Custom value**, formula `System.User.PrincipalName`, so the API scopes results to the person asking and the audit trail shows who did what. (Check the variable resolves in your tenant's test pane.)
- **Details > Authentication: Maker-provided.** The demo connectors use one shared API key, so staff don't each need a connection; per-person scoping comes from `X-Acting-User`. With the Entra ID (OAuth) connector described in `docs/security.md`, switch to *End user* and drop the header.

| Tool | Connector | When the agent should use it | Confirmation |
|---|---|---|---|
| Get client summary | PracticeHub | First call for "how is X doing", "what's holding up X" | No |
| List clients | PracticeHub | Find a client by partial name | No |
| List document requests | PracticeHub | "What are we still waiting on" | No |
| List engagements | PracticeHub | "What's due this week", "what's ready to bill" | No |
| Get engagement work in progress | LedgerBill | "How much unbilled time on X" | No |
| Get client balance / List invoices | LedgerBill | "Does X owe us anything" | No |
| Get receivables summary | LedgerBill | "How are collections" (partner and billing admin get firm-wide numbers; others only their clients) | No |
| Create document request | PracticeHub | "Ask the Okafors for their daycare receipts" | **Yes** |
| Send reminder now | Agent flow, [Flow 5](../flows/05-agent-send-reminder.md) | "Remind Nina about the K-1" | **Yes** |

Not exposed to the agent: approve or reject invoice, record payment, change engagement status, classify document. Those stay with the flows and people. The connector marks them `x-ms-visibility: none`.

## Topics

With generative orchestration most questions route straight to tools and knowledge. Keep a few explicit topics:

| Topic | Trigger | What it does |
|---|---|---|
| Confirm client outreach | Called before *Create document request* and *Send reminder now* | Shows "Send Lena Okafor a reminder for: Daycare provider receipts, W-2 for Lena?" with Yes / No. Only Yes continues. |
| Not your client | The connector returns 403 | "That client isn't assigned to you. Their accountant is <name>, or ask Dana." No details leak. |
| Sensitive data guard | User pastes or asks for SSNs, bank or card numbers | Declines to repeat or store them and points to the secure portal |
| Escalate | "Talk to a person", or two failed answers | Posts to the *Intake* channel with the question, and tells the user who will follow up |
| System: Conversation start | Greeting | "Ask me about a client's status, missing documents, billing, or firm policy." |

## Build steps (about 45 minutes in a test tenant)

1. Create the agent in Copilot Studio in the same environment as the connectors. Name *Cedarbrook Assistant*. Paste [`instructions.md`](instructions.md).
2. Settings > Security > Authentication: *Authenticate with Microsoft*, require users to sign in.
3. Knowledge: add the *Firm Knowledge* and *Clients* SharePoint libraries. Turn off *Use general knowledge* and web search.
4. Tools > Add a tool > Connector: add the PracticeHub and LedgerBill operations in the table above. For each, set `X-Acting-User` and *Authentication* as described above, edit the description if needed, and set **Details > Ask the end user before running: Yes** for the two write tools.
5. Tools > Add a tool > Agent flow: build [Flow 5](../flows/05-agent-send-reminder.md) and add it.
6. Add the topics above. Topic *Not your client*: in the tool's error handling, check for status 403.
7. Test with [`test-cases.md`](test-cases.md) signed in as different staff members.
8. Publish to Teams and Microsoft 365 Copilot; in Teams admin, allow the app only for the staff group.
