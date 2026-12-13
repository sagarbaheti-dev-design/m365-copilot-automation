"""Build Power Platform custom connector definitions (OpenAPI 2.0) from the live API.

Custom connectors import only OpenAPI 2.0 (Swagger). FastAPI publishes
OpenAPI 3.1, so this script converts the subset the demo uses and adds the
Power Platform extensions that make the connectors pleasant in the flow
designer and in Copilot Studio:

- x-ms-summary on every parameter and property (friendly labels)
- x-ms-visibility to hide plumbing such as X-Acting-User
- plain-language descriptions, which Copilot Studio reads to decide when to
  call each action

Usage:
    python connectors/build_connectors.py --host your-app.azurewebsites.net
Writes practicehub.swagger.json and ledgerbill.swagger.json next to this file.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "api"))

os.environ.setdefault("DEMO_API_KEY", "build-only")
from app.main import app  # noqa: E402

CONNECTORS = {
    "practicehub": {
        "tag": "Practice management",
        "title": "Cedarbrook PracticeHub (demo)",
        "description": "Clients, engagements and document requests for the fictional Cedarbrook CPA Group.",
        "brand": "#1F6F50",
    },
    "ledgerbill": {
        "tag": "Billing",
        "title": "Cedarbrook LedgerBill (demo)",
        "description": "Time, work in progress, invoices, payments and aging for the fictional Cedarbrook CPA Group.",
        "brand": "#22577A",
    },
}

# Descriptions Copilot Studio uses to pick a tool. Written for the model, but
# short enough to read well in the flow designer too.
DESCRIPTIONS = {
    "ListClients": "Find clients by name or ID. Returns only clients the signed-in staff member is allowed to see.",
    "MatchClientByEmail": "Match an incoming email's sender to a client by contact email, other known email or company domain. Used by the intake flow.",
    "GetClient": "Get a client's contact details, assigned accountant and SharePoint folder.",
    "GetClientSummary": "One-call status of a client: open engagements, documents still outstanding, unbilled time and open or overdue balance. Use this first when someone asks how a client is doing or what is holding up their work.",
    "ListClientEngagements": "List every engagement (tax return, bookkeeping, payroll, review) for one client.",
    "ListEngagements": "List engagements across clients, filtered by status (for example Ready to bill or Awaiting documents), owner email, or due within N days.",
    "GetEngagement": "Get one engagement's type, tax year, status, owner, due date and fee arrangement.",
    "UpdateEngagementStatus": "Change an engagement's status. Confirm with the user before calling.",
    "ListDocumentRequests": "List document requests. Use status=Requested to find documents a client still owes; older_than_days finds stale requests.",
    "CreateDocumentRequest": "Add a new document request to an engagement, for example ask for a missing 1099. Confirm with the user before calling.",
    "MarkDocumentReceived": "Mark a document request as received and record where the file was filed.",
    "LogReminder": "Record that a client was reminded about an outstanding document.",
    "ClassifyDocument": "Suggest the document type, tax year, standard file name, target SharePoint folder and the open request an incoming file satisfies.",
    "ListTimeEntries": "List time entries for an engagement, optionally only unbilled ones.",
    "GetEngagementWip": "Unbilled hours, their value and the amount that would be billed for an engagement (fixed fee or hourly).",
    "CreateDraftInvoice": "Create a draft invoice from an engagement's unbilled work. The invoice waits in Pending approval for a partner.",
    "ListInvoices": "List invoices by status or client, or only overdue invoices.",
    "GetInvoice": "Get one invoice with its lines, total, amount paid and balance.",
    "ApproveInvoice": "Approve a pending invoice so it is issued. Only a partner should approve.",
    "RejectInvoice": "Void a pending invoice with a reason; its time goes back to unbilled.",
    "RecordPayment": "Record a client payment against an issued invoice.",
    "GetClientBalance": "Open and overdue balance for one client, and how many days the oldest overdue invoice is late.",
    "GetReceivablesSummary": "Firm-wide receivables snapshot: open and overdue totals, aging buckets and the five oldest overdue invoices with client names. Use for 'how are collections' questions.",
    "GetArAging": "Accounts receivable aging buckets: current, 1-30, 31-60, 61-90 and 90+ days past due.",
}

# Operations Copilot Studio should use. Writes stay with flows and people, except
# the two low-risk writes the agent may do after the user confirms.
COPILOT_SAFE = {
    "ListClients", "GetClient", "GetClientSummary", "ListClientEngagements", "ListEngagements",
    "GetEngagement", "ListDocumentRequests", "CreateDocumentRequest", "LogReminder",
    "GetEngagementWip", "ListInvoices", "GetInvoice", "GetClientBalance", "GetArAging", "GetReceivablesSummary",
}


def humanize(name: str) -> str:
    words = re.sub(r"[_\-]+", " ", name)
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", words)
    return words[:1].upper() + words[1:]


def convert_schema(s: dict) -> dict:
    """Convert an OpenAPI 3.1 schema fragment to OpenAPI 2.0."""
    s = copy.deepcopy(s)
    if "$ref" in s:
        return {"$ref": s["$ref"].replace("#/components/schemas/", "#/definitions/")}
    if "anyOf" in s:
        options = [o for o in s.pop("anyOf") if o.get("type") != "null"]
        nullable = len(options) == 1
        base = convert_schema(options[0]) if options else {"type": "string"}
        if "$ref" in base:
            # Swagger 2.0 can't put siblings next to $ref; wrap with allOf.
            base = {"allOf": [base]}
        for key in ("title", "description", "default", "examples"):
            if key in s:
                base.setdefault(key, s[key])
        if nullable:
            base["x-nullable"] = True
        s = base
    if "allOf" in s:
        s["allOf"] = [convert_schema(x) for x in s["allOf"]]
    if "items" in s:
        s["items"] = convert_schema(s["items"])
    if "properties" in s:
        s["properties"] = {k: convert_schema(v) for k, v in s["properties"].items()}
        for k, v in s["properties"].items():
            if "$ref" not in v:
                v.setdefault("x-ms-summary", v.get("title") or humanize(k))
    if "examples" in s:
        ex = s.pop("examples")
        if isinstance(ex, list) and ex:
            s["example"] = ex[0]
    if "exclusiveMinimum" in s and not isinstance(s["exclusiveMinimum"], bool):
        s["minimum"] = s.pop("exclusiveMinimum")
        s["exclusiveMinimum"] = True
    s.pop("const", None)
    return s


def convert_param(p: dict) -> dict:
    schema = convert_schema(p.get("schema", {}))
    out = {
        "name": p["name"],
        "in": p["in"],
        "required": p.get("required", False),
        "type": schema.get("type", "string"),
        "x-ms-summary": humanize(p["name"]) if p["name"] not in ("X-Acting-User",) else "Acting user (UPN)",
    }
    desc = p.get("description") or schema.get("description")
    if desc:
        out["description"] = desc
    for key in ("enum", "minimum", "maximum", "default", "format"):
        if key in schema:
            out[key] = schema[key]
    if "allOf" in schema and len(schema["allOf"]) == 1:
        ref = schema["allOf"][0].get("$ref")
        if ref:
            out["type"] = "string"
            out["x-ms-ref"] = ref
    if p["name"] == "X-Acting-User":
        out["x-ms-visibility"] = "advanced"
        out["description"] = ("Email/UPN of the staff member the call is made for. Copilot Studio fills this "
                              "from the signed-in user; scheduled flows leave it empty.")
    return out


def build(tag: str, meta: dict, host: str) -> dict:
    spec = app.openapi()
    comps = spec.get("components", {}).get("schemas", {})
    paths: dict = {}
    used_refs: set[str] = set()

    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            if tag not in op.get("tags", []):
                continue
            op_id = op["operationId"]
            params = [convert_param(p) for p in op.get("parameters", []) if p["name"] != "X-API-Key"]
            # Enum params referencing a schema: inline the enum values.
            for prm in params:
                ref = prm.pop("x-ms-ref", None)
                if ref:
                    enum = comps[ref.split("/")[-1]].get("enum")
                    if enum:
                        prm["enum"] = enum
            body = op.get("requestBody", {}).get("content", {}).get("application/json")
            if body:
                params.append({"name": "body", "in": "body", "required": True,
                               "schema": convert_schema(body["schema"]), "x-ms-summary": "Body"})
            resp_ok = next((c for c in ("200", "201") if c in op["responses"]), "200")
            resp_schema = op["responses"][resp_ok].get("content", {}).get("application/json", {}).get("schema")
            responses = {resp_ok: {"description": "Success"}}
            if resp_schema:
                responses[resp_ok]["schema"] = convert_schema(resp_schema)
            responses["401"] = {"description": "Missing or invalid API key"}
            responses["403"] = {"description": "The acting user may not see this client"}
            responses["404"] = {"description": "Not found"}
            entry = {
                "operationId": op_id,
                "summary": op.get("summary", humanize(op_id)),
                "description": DESCRIPTIONS.get(op_id, op.get("summary", "")),
                "parameters": params,
                "responses": responses,
                "x-ms-visibility": "important" if op_id in COPILOT_SAFE else "none",
            }
            paths.setdefault(path, {})[method] = entry
            used_refs.update(re.findall(r'#/(?:components/schemas|definitions)/([A-Za-z0-9_]+)', json.dumps(op)))

    # Pull in nested schema references.
    pending = list(used_refs)
    while pending:
        name = pending.pop()
        for ref in re.findall(r'#/components/schemas/([A-Za-z0-9_]+)', json.dumps(comps.get(name, {}))):
            if ref not in used_refs:
                used_refs.add(ref)
                pending.append(ref)
    definitions = {n: convert_schema(comps[n]) for n in sorted(used_refs) if n in comps and n != "HTTPValidationError" and n != "ValidationError"}

    return {
        "swagger": "2.0",
        "info": {"title": meta["title"], "description": meta["description"], "version": spec["info"]["version"],
                 "contact": {"name": "Demo connector"}},
        "host": host,
        "basePath": "/",
        "schemes": ["https"],
        "consumes": ["application/json"],
        "produces": ["application/json"],
        "paths": paths,
        "definitions": definitions,
        "securityDefinitions": {"api_key": {"type": "apiKey", "in": "header", "name": "X-API-Key"}},
        "security": [{"api_key": []}],
        "x-ms-connector-metadata": [
            {"propertyName": "Website", "propertyValue": "https://github.com/"},
            {"propertyName": "Categories", "propertyValue": "Productivity;Finance"},
        ],
    }


def api_properties(meta: dict) -> dict:
    """apiProperties.json for the Power Platform connector CLI (paconn / pac connector)."""
    return {
        "properties": {
            "connectionParameters": {
                "api_key": {
                    "type": "securestring",
                    "uiDefinition": {
                        "displayName": "API key",
                        "description": "The X-API-Key value for the demo API",
                        "tooltip": "Stored in the connection, never in a flow",
                        "constraints": {"tabIndex": 2, "clearText": False, "required": "true"},
                    },
                }
            },
            "iconBrandColor": meta["brand"],
            "capabilities": [],
            "publisher": "Demo",
            "stackOwner": "Demo",
        }
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="your-api-host.azurewebsites.net",
                    help="Public host name of the deployed API (no https://)")
    args = ap.parse_args()
    for name, meta in CONNECTORS.items():
        out = HERE / f"{name}.swagger.json"
        out.write_text(json.dumps(build(meta["tag"], meta, args.host), indent=2) + "\n")
        props = HERE / f"{name}.apiProperties.json"
        props.write_text(json.dumps(api_properties(meta), indent=2) + "\n")
        print(f"wrote {out.name} and {props.name}")


if __name__ == "__main__":
    main()
