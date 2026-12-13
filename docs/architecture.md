# Architecture

## The firm (fictional)

**Cedarbrook CPA Group** is a six-person accounting firm: a managing partner, a senior and a staff accountant, a billing admin and two seasonal preparers. It runs on Microsoft 365 plus two line-of-business systems that most small firms have in some form:

- **PracticeHub**, practice management: clients, engagements (returns, bookkeeping, payroll), and the list of documents each client still owes.
- **LedgerBill**, billing: time entries, invoices, payments.

Their pain is the same as most small firms in tax season: documents arrive by email in every format, someone renames and files them by hand, clients get chased inconsistently, billing waits for month-end, and nobody can quickly answer "where are we with this client?"

## How it fits together

```mermaid
flowchart LR
    subgraph Clients["Clients"]
        C1([Client email])
    end

    subgraph M365["Microsoft 365 tenant"]
        MB[(docs@ shared mailbox)]
        SP[(SharePoint<br/>Clients library<br/>Firm Knowledge library)]
        T[Teams<br/>Intake and Billing channels]
        AP[Approvals]
        subgraph PA["Power Automate"]
            F1[Flow 1<br/>Document intake]
            F2[Flow 2<br/>Missing-doc reminders]
            F3[Flow 3<br/>Ready to bill approval]
            F4[Flow 4<br/>Receivables digest]
            F5[Flow 5<br/>Agent flow: send reminder]
        end
        subgraph CS["Copilot Studio"]
            AG[Cedarbrook Assistant<br/>staff agent]
        end
        CC1{{PracticeHub<br/>custom connector}}
        CC2{{LedgerBill<br/>custom connector}}
    end

    subgraph API["Demo APIs (FastAPI)"]
        PM[/pm practice management/]
        BL[/billing/]
    end

    C1 --> MB --> F1
    F1 --> SP
    F1 --> T
    F1 -- reply --> C1
    F2 -- reminder --> C1
    F3 --> AP --> F3
    F3 -- invoice --> C1
    F4 --> T
    F1 & F2 & F5 --> CC1
    F3 & F4 --> CC2
    AG --> CC1 & CC2
    AG --> SP
    AG --> F5
    CC1 -- "HTTPS + X-API-Key" --> PM
    CC2 -- "HTTPS + X-API-Key" --> BL
    Staff([Staff in Teams]) <--> AG
```

## Components

| Piece | Built with | Where in this repo |
|---|---|---|
| Practice-management and billing APIs | Python, FastAPI, in-memory seed data, 34 tests | `api/` |
| Custom connectors | OpenAPI 2.0 generated from the API, with Power Platform extensions | `connectors/` |
| Five flows | Power Automate cloud flows and one agent flow | `flows/` (build guides with exact expressions) |
| Staff agent | Copilot Studio, generative orchestration, SharePoint knowledge, connector tools | `copilot-agent/` |
| Firm knowledge | Five handbook documents (Word) for the agent to ground on | `copilot-agent/knowledge/` |
| Local simulator | Python, runs flows 1 to 4 against the API with folders standing in for Microsoft 365 | `simulator/` |

## Flow summary

| Flow | Trigger | Does | Human in the loop |
|---|---|---|---|
| 1 Document intake | Email to docs@ | Match client, classify, rename, file, close request, reply, alert | Unknown senders and unclear files go to review |
| 2 Missing-doc reminders | Weekdays 8 AM | One reminder per client, log it, escalate to a call | Accountant decides on the call |
| 3 Ready to bill | Hourly | Draft invoice, partner approval, issue and email | Partner approves every invoice |
| 4 Receivables digest | Mondays 7:30 AM | Aging and oldest overdue to Teams | Billing admin follows up |
| 5 Send reminder now | Called by the agent | Email and log a reminder | Staff member confirms in chat |

## Why it's split this way

- **The APIs own the business rules** (who can see which client, what a draft invoice contains, when an engagement moves forward). Flows stay short and readable, which matters when a small firm has to maintain them after the consultant leaves.
- **Flows own the Microsoft 365 work** (mail, files, Teams, approvals) through standard connectors and the firm's own permissions.
- **The agent reads; flows and people write.** The agent's only writes are two low-risk client contacts, each confirmed in chat.
- **Everything client-facing waits for a person** except acknowledgements and reminders, which carry no client data beyond document names.
