"""Make `run_eval` and the API package importable when running eval tests.

Run from the repo root or from ``api/``::

    cd api && uv run pytest ../eval -q
"""

import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
for path in (EVAL_DIR, EVAL_DIR.parent / "api"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
