"""Write the JSON Schemas of the configuration (spec 001 T019, spec 002 T014).

``python -m strikelens.config.schema_export`` writes ``config/schema/marketdata.schema.json``
and ``config/schema/marketintel.schema.json``. With ``--check`` it only compares, and exits with
code 1 when a committed file is out of date.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import BaseModel

from strikelens.config.marketdata import MarketDataConfig
from strikelens.config.marketintel import MarketIntelConfig

SCHEMA_PATH = Path("config/schema/marketdata.schema.json")
INTEL_SCHEMA_PATH = Path("config/schema/marketintel.schema.json")

SCHEMAS: dict[Path, type[BaseModel]] = {
    SCHEMA_PATH: MarketDataConfig,
    INTEL_SCHEMA_PATH: MarketIntelConfig,
}


def _text(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n"


def schema_text() -> str:
    return _text(MarketDataConfig)


def intel_schema_text() -> str:
    return _text(MarketIntelConfig)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    check = "--check" in args
    status = 0
    for path, model in SCHEMAS.items():
        text = _text(model)
        if check:
            current = path.read_text(encoding="utf-8") if path.exists() else ""
            if current != text:
                sys.stderr.write(f"{path} is out of date. Run: python -m {__name__}\n")
                status = 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    return status


if __name__ == "__main__":
    sys.exit(main())
