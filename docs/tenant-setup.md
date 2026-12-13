# Building it in a Microsoft 365 test tenant

Everything in this repo runs locally. This guide takes it into a real tenant so the flows and agent run end to end. Plan on half a day the first time.

## 0. Get a tenant

Use a tenant that has nothing to do with any employer or client.

| Option | Cost | Notes |
|---|---|---|
| Microsoft 365 Developer Program sandbox | Free if you qualify | E5 developer tenant. Microsoft now asks for billing-account verification at setup and renews every 60 days with development activity. Not everyone qualifies. |
| Microsoft 365 Business Standard or Basic trial | Free for the trial period, card required | Fallback if the sandbox isn't offered. Cancel before it converts if you don't keep it. |
| Power Apps Developer Plan | Free | Adds a developer environment with premium connectors (needed for custom connectors) to the tenant above |
| Copilot Studio trial | Free trial | Sign up from copilotstudio.microsoft.com with a tenant account |

Check current terms on each sign-up page; they change.

## 1. Users and mailboxes (Microsoft 365 admin center)

1. Create users `dana.whitfield`, `marcus.lee`, `elena.ruiz`, `tom.becker`, and a service account `svc-automation`.
2. Create shared mailboxes `docs` and `billing`. Give `svc-automation` *Full access* and *Send as* on both.
3. Start the API with `DEMO_FIRM_DOMAIN=<yourtenant>.onmicrosoft.com` so the seed staff emails match these users.
4. To send test intake emails from inboxes you control, start the API with `DEMO_CLIENT_EMAILS="CL-1001=<a mailbox you own>,CL-1003=<another>"`.

## 2. Teams

Create a team *Cedarbrook* with channels **Intake** and **Billing**. Add the four staff users.

## 3. SharePoint

1. In the team's site (or a new site *Clients*), create two document libraries: **Clients** and **Firm Knowledge**.
2. Clients library columns: `ClientID` (single line), `DocType` (choice: the types in `api/app/classify.py`), `TaxYear` (number, no commas), `Engagement` (single line).
3. Views: *Received this week* (Created is within 7 days), *Needs review* (folder name contains "Needs review").
4. Create folder `Intake/Needs review`. Client folders are created by the intake flow.
5. Permissions: create groups *Team Elena*, *Team Marcus*, *Partners and Billing*. For each client folder, stop inheriting and grant the client's team plus *Partners and Billing*. (For the demo, doing this for CL-1001 and CL-1005 is enough to show the agent respecting it.)
6. Upload the five files from `copilot-agent/knowledge/` to **Firm Knowledge**.

## 4. Deploy the API

See `api/README.md`. A dev tunnel is fine for a recording; Azure App Service F1 for something that stays up. Then:

```bash
python connectors/build_connectors.py --host <your-public-host>
```

## 5. Custom connectors (make.powerautomate.com, your developer environment)

Portal: *Data > Custom connectors > New custom connector > Import an OpenAPI file*, pick `practicehub.swagger.json`. On the *Security* tab confirm *API Key*, parameter label "API key", name `X-API-Key`, location Header. *Create connector*, wait a few minutes, then *Test* with a new connection and your `DEMO_API_KEY`. Repeat for `ledgerbill.swagger.json`.

CLI alternative (Power Platform CLI):

```bash
pac auth create --environment <env-url>
pac connector create --api-definition-file connectors/practicehub.swagger.json \
  --api-properties-file connectors/practicehub.apiProperties.json
pac connector create --api-definition-file connectors/ledgerbill.swagger.json \
  --api-properties-file connectors/ledgerbill.apiProperties.json
```

Create one connection for each as `svc-automation`.

## 6. Flows

Create a solution *Cedarbrook Automation* and build the flows inside it, in this order: Flow 4 (simplest, proves the connector), Flow 1, Flow 2, Flow 3, Flow 5. Each guide in `flows/` lists every action and expression. Use connection references owned by `svc-automation`.

## 7. Agent

Follow `copilot-agent/README.md`. Test with `copilot-agent/test-cases.md`, signing in as Elena and as Dana.

## 8. Export and commit

*Solutions > Cedarbrook Automation > Export > Unmanaged*. Unzip into `solution/` in this repo (or keep the zip) so the next tenant can import it. Never commit a solution that contains real connection credentials; connection references don't carry secrets, but check before you push.

## 9. Reset between demos

`POST /admin/reset` restores the seed data. Clear the Clients library test files and the outbox of the test mailboxes.
