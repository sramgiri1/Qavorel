"""Repository-wide pytest path bootstrap."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Tests use the committed example as an explicit env-configured path.
# Runtime broker/trading loaders never treat *.example.json as an implicit default.
_EXAMPLE_ETRADE = REPO_ROOT / "projects/alphahunter/broker/etrade/etrade_config.example.json"
_EXAMPLE_AUTOMATION = REPO_ROOT / "projects/alphahunter/automation/config/automation_config.example.json"
if _EXAMPLE_ETRADE.exists():
    os.environ.setdefault("QAVOREL_ETRADE_CONFIG", str(_EXAMPLE_ETRADE))
if _EXAMPLE_AUTOMATION.exists():
    os.environ.setdefault("QAVOREL_AUTOMATION_CONFIG", str(_EXAMPLE_AUTOMATION))
