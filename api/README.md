# Demo APIs

Two mock line-of-business systems for the fictional Cedarbrook CPA Group, in one FastAPI app:

| Prefix | System | Connector |
|---|---|---|
| `/pm` | PracticeHub, practice management: clients, engagements, document requests, document classification | `connectors/practicehub.swagger.json` |
| `/billing` | LedgerBill, billing: time, work in progress, invoices, approvals, payments, aging | `connectors/ledgerbill.swagger.json` |
| `/admin`, `/health` | Reset the seed data, read the audit trail, liveness | not in a connector |

## Run locally

```bash
cd api
python -m pip install -r requirements.txt -r requirements-dev.txt
export DEMO_API_KEY=local-dev-key
uvicorn app.main:app --reload
# Swagger UI: http://127.0.0.1:8000/docs
python -m pytest -q
```

Every call except `/health` needs `X-API-Key`. Add `X-Acting-User: elena.ruiz@cedarbrookcpa.example` to see the API the way a staff accountant does (only her clients); leave it off to act as a scheduled flow.

```bash
curl -s -H "X-API-Key: local-dev-key" -H "X-Acting-User: elena.ruiz@cedarbrookcpa.example" \
  http://127.0.0.1:8000/pm/clients/CL-1003/summary | python -m json.tool
```

## Data

- Seed data lives in `app/store.py`, in memory, and resets on restart or `POST /admin/reset`.
- Dates are relative to today so reminders and overdue invoices always look current. Pin a date with `DEMO_TODAY=2027-02-15`.
- Emails use the reserved `.example` domain. To test real email in a tenant, change the `contact_email` values to mailboxes you own.

## Deploy so Power Automate can reach it

Power Automate and Copilot Studio call connectors from Microsoft's cloud, so the API needs a public HTTPS address. Pick one:

1. **Dev tunnel (quickest, free, good for recording a demo):** run the API locally, then `devtunnel host -p 8000 --allow-anonymous`. Use the tunnel host name in the connector. The API key still protects every call.
2. **Azure App Service (persistent):** `az webapp up --runtime PYTHON:3.12 --sku F1 --name <unique-name>` from the `api` folder, set the startup command to `uvicorn app.main:app --host 0.0.0.0 --port 8000`, and set `DEMO_API_KEY` in Configuration. Or deploy the `Dockerfile` to any container host.

Then rebuild the connector files with your host: `python connectors/build_connectors.py --host <your-host>`.

## Endpoints

Open `/docs` for the full, live list. Highlights:

| Operation | Used by |
|---|---|
| `GET /pm/clients/lookup?email=` | Flow 1, match an email sender to a client (contact, other email, or company domain) |
| `POST /pm/documents/classify` | Flow 1, type, tax year, standard file name, target folder, matching open request |
| `POST /pm/document-requests/{id}/receive` | Flow 1, close a request and record the SharePoint link |
| `GET /pm/document-requests?status=Requested&older_than_days=14` | Flow 2, stale requests |
| `GET /pm/clients/{id}/summary` | Copilot agent, one-call client status |
| `POST /billing/invoices/draft`, `/approve`, `/reject` | Flow 3, the billing approval loop |
| `GET /billing/receivables-summary` | Flow 4 and the agent, collections snapshot |
| `GET /admin/audit` | Demo: every write with the acting user |
