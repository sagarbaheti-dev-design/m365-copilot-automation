# Custom connectors

| File | What it is |
|---|---|
| `practicehub.swagger.json` | PracticeHub connector (clients, engagements, document requests, classification), OpenAPI 2.0 |
| `ledgerbill.swagger.json` | LedgerBill connector (time, WIP, invoices, approvals, payments, receivables), OpenAPI 2.0 |
| `*.apiProperties.json` | Connection settings for the Power Platform CLI (API key as a secure string, brand color) |
| `build_connectors.py` | Regenerates all four files from the FastAPI app |

## Why generated

Power Platform custom connectors import only OpenAPI 2.0, while FastAPI publishes 3.1. The build script converts the API's own schema, so the connectors can't drift from the code (a test fails if they do), and adds what makes them good to use:

- `x-ms-summary` labels on every field, so the flow designer shows "Client id", not `client_id`
- plain-language operation descriptions, which Copilot Studio reads to decide which tool answers a question
- `x-ms-visibility`: read operations are *important* (shown first); approve, reject, payment and classify are *none* (hidden from the agent's tool picker, still callable from flows); `X-Acting-User` is *advanced*
- API-key security in the `X-API-Key` header, stored in the connection

```bash
python connectors/build_connectors.py --host <your-public-host>
```

Import steps are in `docs/tenant-setup.md` (portal or `pac connector create`).
