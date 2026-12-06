"""Standalone CLI script to initialize or reset sahulat.db from Sahulat_Data_Pack/clean/."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sahulat.db import init_db


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize Sahulat SQLite database.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop existing tables and reload fresh data from Sahulat_Data_Pack/clean/.",
    )
    args = parser.parse_args()
    stats = init_db(force_reload=args.reset)
    print("Sahulat SQLite database initialized:")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
