"""Export the live FastAPI OpenAPI 3.1 schema to docs/openapi.json."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main() -> None:
    os.environ.setdefault("DATABASE_URL", "sqlite:///./_openapi_export_unused.db")
    os.environ.setdefault("APP_ENV", "development")
    os.environ.setdefault("ENABLE_DOCS", "true")

    from app.core.config import get_settings
    from app.main import create_app

    get_settings.cache_clear()
    application = create_app()
    schema = application.openapi()
    output = PROJECT_ROOT / "docs" / "openapi.json"
    output.write_text(json.dumps(schema, indent=2), encoding="utf-8")
    print(f"Exported OpenAPI schema ({len(schema.get('paths', {}))} paths) to {output}")


if __name__ == "__main__":
    main()
