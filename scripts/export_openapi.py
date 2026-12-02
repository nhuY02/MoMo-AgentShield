"""Generate the reviewable contract (JSON is also valid YAML 1.2)."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # mockshops lives next to the backend, not inside it

from app.api.main import create_app  # noqa: E402

DESTINATION = ROOT / "docs" / "openapi.yaml"


def render() -> str:
    return (
        json.dumps(
            create_app(expose_docs=True).openapi(), ensure_ascii=False, indent=2, sort_keys=True
        )
        + "\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = render()
    if args.check:
        if DESTINATION.read_text(encoding="utf-8") != expected:
            raise SystemExit(
                "OpenAPI differs; phase-zero review or approved contract change required"
            )
    else:
        DESTINATION.parent.mkdir(parents=True, exist_ok=True)
        DESTINATION.write_text(expected, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
