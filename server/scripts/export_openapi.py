"""Write the API contract to server/openapi.json. With --check, fail if the file is out of date.

uv run python -m scripts.export_openapi          # regenerate
uv run python -m scripts.export_openapi --check  # CI
"""

import json
import sys
from pathlib import Path

from kaabil.main import create_app

OUT = Path(__file__).resolve().parent.parent / "openapi.json"


def render() -> str:
    return json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("openapi.json is out of date: run python -m scripts.export_openapi", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
