#!/usr/bin/env bash
# Creates an isolated workspace for one session: a git worktree on feat/<slug>, its own local database, deps and env.
#   scripts/worktree.sh s1-data
# Result: ../funnel-doctor-s1-data (branch feat/s1-data), database funnel_doctor_s1_data, api/.env wired.
set -euo pipefail
slug="${1:?usage: worktree.sh <slug>, e.g. s1-data}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$(dirname "$ROOT")/funnel-doctor-$slug"
DB="funnel_doctor_${slug//-/_}"
SECRETS="$HOME/.config/funnel-doctor/secrets.env"

git -C "$ROOT" fetch -q origin 2>/dev/null || true
base="dev"; git -C "$ROOT" rev-parse -q --verify origin/dev >/dev/null && base="origin/dev"
git -C "$ROOT" worktree add "$DIR" -b "feat/$slug" "$base"

"$ROOT/scripts/db.sh" create "$DB"
"$ROOT/scripts/db.sh" setup "postgresql://localhost/$DB" >/dev/null

cp "$DIR/api/.env.example" "$DIR/api/.env"
[ -f "$SECRETS" ] && { echo "# --- from $SECRETS" >> "$DIR/api/.env"; cat "$SECRETS" >> "$DIR/api/.env"; }
echo "# --- per-session overrides (win over everything above)" >> "$DIR/api/.env"
echo "DATABASE_URL=postgresql://localhost/$DB" >> "$DIR/api/.env"
echo "APP_ENV=local" >> "$DIR/api/.env"
[ -f "$DIR/web/.env.example" ] && cp "$DIR/web/.env.example" "$DIR/web/.env.local"

(cd "$DIR/api" && uv sync -q)
(cd "$DIR/web" && bun install --silent)
echo; echo "ready: $DIR   (branch feat/$slug, database $DB)"
