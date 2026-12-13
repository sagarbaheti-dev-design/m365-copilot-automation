# Power Automate flows

| # | Flow | Type | Trigger | Guide |
|---|---|---|---|---|
| 1 | Client document intake | Automated | Email arrives in docs@ | [01-document-intake.md](01-document-intake.md) |
| 2 | Missing document reminders | Scheduled | Weekdays 8:00 AM | [02-missing-document-reminders.md](02-missing-document-reminders.md) |
| 3 | Ready to bill, partner approval, invoice | Scheduled | Hourly, business hours | [03-ready-to-bill-approval.md](03-ready-to-bill-approval.md) |
| 4 | Weekly receivables digest | Scheduled | Mondays 7:30 AM | [04-receivables-digest.md](04-receivables-digest.md) |
| 5 | Send a reminder now | Agent flow | Called by Copilot Studio | [05-agent-send-reminder.md](05-agent-send-reminder.md) |

Each guide lists every action with its exact settings and expressions, the error handling, and how to test it. Flows 1 to 4 also run locally in `simulator/run_demo.py`, which follows the same steps against the API.

**Why guides rather than exported flow packages:** an exported flow is tied to the tenant and connections it was built in, so a package from one tenant doesn't import cleanly into another without rework. The guides rebuild cleanly anywhere. Once built, export the solution into `solution/` (see `docs/tenant-setup.md`, step 8) so later tenants can import it.

## Conventions used in every flow

- Built inside a solution, with connection references owned by a service account, not a person
- `Try` and `Catch` scopes; failures post to Teams with a link to the run
- Business rules (who sees what, what a draft invoice contains) live in the API, so flows stay short
- Nothing reaches a client without a human decision, except the intake acknowledgement and reminders, which carry only document names
