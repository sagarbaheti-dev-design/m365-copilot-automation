"""End-to-end: the local flow simulator runs all four flows against the API."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_simulator_end_to_end():
    env = {**os.environ, "DEMO_TODAY": "2027-02-15"}
    out = subprocess.run([sys.executable, str(ROOT / "simulator" / "run_demo.py"), "--reject", "EN-2006"],
                         env=env, capture_output=True, text=True, check=True).stdout
    assert "Matched CL-1001 Maria Alvarez" in out
    assert "No client matches taxhelp-refunds@mail.example" in out
    assert "INV-5007 approved and sent" in out
    assert "was rejected" in out
    log = (ROOT / "simulator" / "output" / "run-log.md").read_text()
    assert "Flow 4" in log
