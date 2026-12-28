#!/usr/bin/env python3
"""Build the Mac preview against KPM Store without modifying its source."""

import json
import os
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
STORE = Path(os.environ.get("KPM_STORE", HERE.parents[1] / "kpm-store")).resolve()
OUTPUT = HERE.parent / "build" / "store-preview"


def build():
    if not (STORE / "native/main.go").is_file():
        raise SystemExit("Set KPM_STORE to your optional kpm-store checkout and rerun make store.")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        overlay = Path(temp) / "overlay.json"
        overlay.write_text(json.dumps({"Replace": {
            "main.go": str(HERE / "preview.go"),
            "catalog.sql": str(STORE / "tests" / "fixtures" / "catalog.sql"),
        }}))
        subprocess.run(
            ["go", "build", "-mod=readonly", "-buildvcs=false", "-overlay", str(overlay),
             "-o", str(OUTPUT), "."],
            cwd=STORE / "native", check=True, env=dict(os.environ, CGO_ENABLED="0"),
        )


if __name__ == "__main__":
    build()
