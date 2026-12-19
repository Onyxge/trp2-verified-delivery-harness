"""Run the examiner and the gate on a mold file, offline (no release, no model):

    uv run python scripts/examine_mold.py <mold.json> <out_dir>

Writes <out_dir>/checks.json and <out_dir>/gate.json: the checks written from the mold, each check's
result, which planted bugs were caught and by what, and which rules only the desk's behaviour covers.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

from harness.examiner.examiner import run_gate, write_checks

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    mold_path, out = Path(sys.argv[1]), Path(sys.argv[2])
    mold = json.loads(mold_path.read_text())
    if not isinstance(mold.get("approval"), dict) or not isinstance(mold.get("rules"), list):
        sys.exit(f"{mold_path.name}: not a well-formed mold (the interview's gate refused it); skipped")
    with tempfile.TemporaryDirectory() as tmp:
        spec = write_checks("mold", "offline", mold, Path(tmp))
        record = run_gate(spec, mold, ROOT / "app_kit" / "guards.py", [])
        record["mold_file"] = str(mold_path)
        record["checks_file"] = str(out / "checks.json")
        out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(spec, out / "checks.json")
        (out / "gate.json").write_text(json.dumps(record, indent=1))
    print(f"{mold_path.name}: passed={record['passed']} checks {record['checks_passed']}/{record['checks_total']} "
          f"bugs {record['bugs_caught']}/{record['bugs_total']} behaviour-only {len(record['behaviour_only_rules'])} of "
          f"{len(record['coverage'])} rules")
