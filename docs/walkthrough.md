# Two-minute walkthrough

A script for a screen recording, or for a live call with a prospective client. Times are approximate.

## Version A: live tenant (after setup)

**0:00 to 0:15. The problem.** "Cedarbrook is a six-person accounting firm. In tax season, documents arrive by email in every shape, someone files them by hand, clients get chased when someone remembers, and billing waits for month-end. Here's the same firm with Power Automate and a Copilot agent doing the busywork."

**0:15 to 0:45. Intake.** Send an email from a test client mailbox with `Scan_W2_2026.pdf` and `Coastal Bank 1099-INT 2026.pdf` to docs@. Switch to SharePoint: both files appear in `Clients/CL-1001 Maria Alvarez/2026/...` with standard names and metadata. Show the client's inbox: "We received your W-2 and 1099-INT. That's everything." Show Teams: Elena gets "All documents are in for Maria Alvarez."

**0:45 to 0:55. The safety net.** Send a file from an unknown address. It lands in *Needs review*, nobody gets a reply, and *Intake* gets an alert. "No phishing confirmations, no client folders polluted."

**0:55 to 1:20. Billing.** Show Flow 3's approval card in Teams for the Bluefin bookkeeping invoice: $807.50, 6.5 hours. Approve. Show the client email with the invoice. "Nothing goes to a client without a partner's yes, and the approval is on record."

**1:20 to 1:50. The agent.** In Teams, signed in as Elena:
- "What are we still waiting on from the Okafors?" (lists three documents from PracticeHub)
- "Can I email a finished return to a client?" (no, with a link to the data-handling policy)
- "Does Gulfview owe us anything?" ("That client isn't assigned to you. Ask Dana.")
- "Remind Lena about the outstanding documents." (confirms, then sends through the agent flow)

**1:50 to 2:00. Close.** "Two custom connectors, five flows, one agent, all built on the firm's existing Microsoft 365. Code, connector specs and build guides are in the repo."

## Version B: no tenant yet (simulator)

Use this to show the logic before the tenant is ready.

```bash
cd api && python -m pip install -r requirements.txt -r requirements-dev.txt && cd ..
python simulator/run_demo.py --reject EN-2006
```

Narrate the console output by flow: the intake decisions (matched by contact email, other email, and company domain; the unknown sender held; the photo sent to review), the reminder run skipping a client who just sent documents, one invoice approved and one rejected, and the receivables digest. Then open `simulator/output/` to show the filed SharePoint tree, the outbox and `teams.md`. Finish in the browser at `http://127.0.0.1:8000/docs` with the API running, calling `GET /pm/clients/CL-1005/summary` as Elena to show the 403.

## Recording tips

- 1080p, browser zoom 125%, hide bookmarks, use a clean test profile.
- Pre-stage the emails as drafts so you only press Send.
- Run `POST /admin/reset` right before recording.
