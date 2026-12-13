"""The committed connector files must match the API and be valid OpenAPI 2.0."""
import json
import subprocess
import sys
from pathlib import Path

from openapi_spec_validator import validate

ROOT = Path(__file__).resolve().parents[2]
CONNECTORS = ROOT / "connectors"


def test_connectors_valid_and_in_sync(tmp_path):
    before = {p.name: p.read_text() for p in CONNECTORS.glob("*.json")}
    host = json.loads(before["practicehub.swagger.json"])["host"]
    subprocess.run([sys.executable, str(CONNECTORS / "build_connectors.py"), "--host", host], check=True,
                   capture_output=True)
    after = {p.name: p.read_text() for p in CONNECTORS.glob("*.json")}
    assert before == after, "Connector files are stale: run python connectors/build_connectors.py"
    for name in ("practicehub", "ledgerbill"):
        spec = json.loads(after[f"{name}.swagger.json"])
        assert spec["swagger"] == "2.0"
        validate(spec)
        assert len(json.dumps(spec)) < 1_000_000  # custom connector import limit
        for ops in spec["paths"].values():
            for op in ops.values():
                assert op["description"], op["operationId"]
