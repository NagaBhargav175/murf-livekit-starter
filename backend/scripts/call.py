"""Entry point for Rakshak's outbound dialer.

Run from the backend directory:

    uv run python scripts/call.py --to +919876543210 --alert flood --district Darbhanga
    uv run python scripts/call.py --list-alerts
    uv run python scripts/call.py --report
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from outbound.dialer import main

if __name__ == "__main__":
    raise SystemExit(main())
