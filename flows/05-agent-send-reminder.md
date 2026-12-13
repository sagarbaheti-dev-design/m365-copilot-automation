# Flow 5: Agent flow, "send this client a reminder now"

**What it does:** lets the Copilot Studio agent send a client a reminder when a staff member asks for one in chat ("remind the Okafors about the brokerage form"). The agent confirms first, then calls this flow. The flow sends the email from the shared mailbox, logs the reminder, and returns a one-line result to the agent.

This is the bridge between the two products: the agent decides *what* to do in conversation, the flow does the work with the firm's connections and rules.

| | |
|---|---|
| Type | Agent flow (Copilot Studio) |
| Trigger | **When an agent calls the flow** (older tenants: *Run a flow from Copilot*) |
| Inputs | `ClientId` (text), `RequestIds` (text, comma separated, optional), `RequestedBy` (text: the staff member's UPN) |
| Output | **Respond to the agent**: `Result` (text) |
| Connections | PracticeHub (custom), Office 365 Outlook |

## Steps

| # | Action | Settings and expressions |
|---|---|---|
| 1 | **List document requests** (PracticeHub) | client_id: the `ClientId` input, status: `Requested`, X-Acting-User: `RequestedBy` (so the API refuses clients the person isn't assigned to) |
| 2 | **Filter array** | If `RequestIds` is not empty: `@contains(split(<RequestIds input>, ','), item()?['id'])` (pick the input from dynamic content) |
| 3 | **Condition** | `equals(length(body('Filter_array')), 0)`: respond "Nothing is outstanding for that client." and stop |
| 4 | **Get client** (PracticeHub) | with X-Acting-User |
| 5 | **Send an email from a shared mailbox (V2)** | Same template as Flow 2, signed with the requester's name |
| 6 | **Apply to each** → **Log reminder** | channel `Email`, X-Acting-User = requester |
| 7 | **Respond to the agent** | `Result`: `concat('Sent ', body('Get_client')?['contact_name'], ' a reminder for ', length(body('Filter_array')), ' document(s).')` |

## Guardrails

- The agent topic asks "Send <client> a reminder for <docs>?" and only calls the flow on a yes.
- Passing `RequestedBy` through `X-Acting-User` means a staff member can't use the agent to email a client they don't work on; the API returns 403 and the agent says so.
- Agent flows run with the maker's connections, so give the flow its own service account with send-as on `docs@` only.
- The flow must answer the agent within 100 seconds, with *Asynchronous response* off in **Respond to the agent**, and must be published before it can be added as a tool. This flow finishes in a few seconds.
