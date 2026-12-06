#!/usr/bin/env python3
"""planning-beta's only entry point. `plan.py --help` lists the commands; `plan.py help` the flow."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from planlib.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
