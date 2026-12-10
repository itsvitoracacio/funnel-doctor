#!/usr/bin/env bash
# Writes the API contract to docs/openapi.json. The frontend generates its TypeScript types from it:
#   cd web && bun run gen:api
set -euo pipefail
cd "$(dirname "$0")/../api"
uv run python - <<'PY'
import json, pathlib
from app.main import app
out = pathlib.Path("../docs/openapi.json")
out.write_text(json.dumps(app.openapi(), indent=2) + "\n")
print("wrote", out.resolve())
PY
