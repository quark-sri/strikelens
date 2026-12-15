"""Write the JSON Schema of the configuration (tasks T019).

``python -m strikelens.config.schema_export`` writes ``config/schema/marketdata.schema.json``.
With ``--check`` it only compares, and exits with code 1 when the committed file is out of date.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from strikelens.config.marketdata import MarketDataConfig

SCHEMA_PATH = Path("config/schema/marketdata.schema.json")


def schema_text() -> str:
    return json.dumps(MarketDataConfig.model_json_schema(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    text = schema_text()
    if "--check" in args:
        current = SCHEMA_PATH.read_text(encoding="utf-8") if SCHEMA_PATH.exists() else ""
        if current != text:
            sys.stderr.write(f"{SCHEMA_PATH} is out of date. Run: python -m {__name__}\n")
            return 1
        return 0
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
