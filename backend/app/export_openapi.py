"""Write the public schema consumed by the Studio TypeScript client."""

import json
from pathlib import Path

from app.main import app


def main():
    path = Path(__file__).resolve().parents[2] / "frontend/src/api/openapi.json"
    path.write_text(
        json.dumps(app.openapi(), sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
