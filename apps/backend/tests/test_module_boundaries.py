import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("modules", "forbidden"),
    [
        (("portfolio.valuation", "portfolio.accounting"), ("fastapi", "google.cloud.firestore")),
        (("market_data.yahoo", "market_data.twelve_data", "market_data.fx", "market_data.nav"),
         ("fastapi", "google.cloud.firestore")),
        (("market_job", "portfolio_job"), ("fastapi",)),
    ],
)
def test_backend_entry_points_respect_import_boundaries(modules, forbidden):
    # A fresh process catches indirect imports even when TestClient is already
    # loaded by the other tests in this process.
    source = Path(__file__).resolve().parents[1] / "src"
    code = """
import importlib
import sys

modules, forbidden = sys.argv[1].split(","), sys.argv[2].split(",")
for module in modules:
    importlib.import_module("wealthfolio_api." + module)
loaded = sorted(name for name in sys.modules if
                any(name == prefix or name.startswith(prefix + ".") for prefix in forbidden))
assert not loaded, loaded
"""
    result = subprocess.run(
        [sys.executable, "-c", code, ",".join(modules), ",".join(forbidden)],
        env=os.environ | {"PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
