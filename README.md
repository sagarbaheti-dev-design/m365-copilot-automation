# Microsoft 365 automation reference: Power Automate, Copilot Studio, custom connectors

**Power Automate + Copilot Studio + custom APIs, stitched together around one realistic scenario.**

Reference build, written December 2026. Sample scenario: a fictional small accounting practice. The same patterns (document intake, reminders, approvals, a permission-aware staff agent) apply to any small professional-services firm on Microsoft 365.

![CI](../../actions/workflows/ci.yml/badge.svg)

## The problem

A six-person accounting firm loses hours every tax season to the same chores: downloading and renaming client documents, chasing missing forms, waiting until month-end to bill, and digging through folders to answer "where are we with this client?" This build automates those chores on the firm's existing Microsoft 365, with the guardrails a firm handling confidential client files needs.

> **Cedarbrook CPA Group is fictional.** All people, firms, emails and amounts are made up, and emails use the reserved `.example` domain. This is an original reference build, not code or data from any employer or client.

## What it shows

| Capability | Built with |
|---|---|
| **Client documents file themselves.** Emails to docs@ are matched to the client, each attachment is classified, renamed to the firm's convention and filed in the right SharePoint folder, the request is ticked off, and the client gets an accurate "received / still missing" reply. | Power Automate, SharePoint, Outlook, custom connector |
| **Safe by default.** Unknown senders get no reply and their files are quarantined. Unclear files go to review. | Flow logic + API rules |
| **Consistent follow-up.** One reminder per client per week for stale requests; the accountant is told to call after two. | Scheduled flow |
| **Billing without month-end.** "Ready to bill" builds a draft invoice from time or fixed fee, the partner approves in Teams, the client gets the invoice. | Power Automate, Approvals, custom connector |
| **A staff agent that knows the firm.** Answers client-status questions from the APIs and policy questions from the firm's documents, sees only the asker's clients, and contacts clients only after they confirm. | Copilot Studio, SharePoint knowledge, connector tools, agent flow |
| **Monday receivables digest** in the Billing channel. | Scheduled flow, Teams |

## See it in two minutes (no Microsoft 365 needed)

```bash
git clone <this repo> && cd m365-copilot-automation
python -m pip install -r api/requirements.txt -r api/requirements-dev.txt
python simulator/run_demo.py --reject EN-2006
```

The simulator runs the four flows step by step against the demo APIs and writes what Microsoft 365 would have done into `simulator/output/`: the filed SharePoint tree, the client emails, the Teams messages and a run history. Sample of the console:

```text
=== Flow 1: Client document intake ===
  OK Matched CL-1001 Maria Alvarez by contact email
  OK Scan_W2_2026.pdf -> W-2 2026, saved as Clients/CL-1001 Maria Alvarez/2026/W-2/CL-1001_W-2_2026_...pdf; closed request DR-3001
  OK Teams -> Chat with elena.ruiz@...: All requested documents are in for Maria Alvarez (Individual tax return (1040)).
  !! No client matches taxhelp-refunds@mail.example; files held in Intake/Needs review, no reply sent
=== Flow 3: Ready to bill -> partner approval -> invoice ===
  OK EN-2003 Bluefin Marine Supply LLC: draft INV-5007 for $807.50 (6.5 h, hourly fee)
  OK INV-5007 approved and sent; engagement EN-2003 marked Billed
```

Explore the APIs: `cd api && uvicorn app.main:app --reload`, then open http://127.0.0.1:8000/docs (key: `local-dev-key`).

A narrated script for the live-tenant version is in [docs/walkthrough.md](docs/walkthrough.md).

## Architecture

```mermaid
flowchart LR
    Client([Client email]) --> MB[(docs@ mailbox)] --> PA[Power Automate<br/>5 flows]
    PA --> SP[(SharePoint)]
    PA --> T[Teams + Approvals]
    PA -- replies, reminders, invoices --> Client
    Staff([Staff in Teams]) <--> AG[Copilot Studio agent]
    AG --> SP
    AG --> PA
    PA & AG --> CC{{Custom connectors}}
    CC -- HTTPS + API key --> API[Practice mgmt + Billing APIs]
```

Full diagram and design reasoning: [docs/architecture.md](docs/architecture.md).

## Repository map

| Folder | What's inside |
|---|---|
| [`api/`](api) | FastAPI mock of a practice-management system and a billing system: 24 endpoints, per-user access rules, audit trail, 34 tests |
| [`connectors/`](connectors) | Power Platform custom connectors (OpenAPI 2.0), generated from the API so they never drift |
| [`flows/`](flows) | Build guides for five flows with every action and expression |
| [`copilot-agent/`](copilot-agent) | Agent design, instructions, tools, topics, test script, and the firm's knowledge documents |
| [`simulator/`](simulator) | Runs the flows locally with folders standing in for Microsoft 365 |
| [`docs/`](docs) | Architecture, security and permissions, tenant setup, two-minute walkthrough |

## Tests

```bash
cd api && python -m pip install -r requirements.txt -r requirements-dev.txt && pytest
```

34 tests cover the API (including per-user access rules and the audit trail), the document classifier, the connector specs and the simulator. The connector specs are generated from the API, so they can't drift from it. CI runs the tests and the simulator on every push.

## Security choices, briefly

- The agent signs users in with Entra ID and passes the user to the APIs, which return only that person's clients. SharePoint knowledge is read with the user's own permissions.
- API keys live in connector connections, never in flows or code.
- DLP policy keeps business connectors apart from consumer ones.
- Partners approve every invoice; staff confirm every client contact the agent makes; unknown senders never get a reply.
- Production path: switch the connectors from API key to OAuth with Entra ID so identity comes from a token.

Details: [docs/security.md](docs/security.md).

## Build it in a tenant

[docs/tenant-setup.md](docs/tenant-setup.md) walks through users, shared mailboxes, SharePoint, deploying the API, importing the connectors, building the flows and the agent, and exporting the solution.

## Limits

- Not yet built in a live Microsoft 365 tenant. The flows and the agent are step-by-step build guides, not exported solution packages. [docs/tenant-setup.md](docs/tenant-setup.md) covers the build.
- The practice-management and billing systems are mock APIs. A real firm would connect its own systems or swap these for their connectors.
- The connectors use an API key. The production path is OAuth with Entra ID, described in [docs/security.md](docs/security.md).
- The simulator stands in for Microsoft 365 with local folders, so it shows the logic, not the Microsoft 365 screens.

## License

MIT
