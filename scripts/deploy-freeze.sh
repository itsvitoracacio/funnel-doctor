#!/usr/bin/env bash
# One reversible switch per Vercel project: no build starts for any branch while frozen.
#
#   scripts/deploy-freeze.sh status     show the ignored build step of both projects (read only)
#   scripts/deploy-freeze.sh freeze     set it to "exit 0" (every build is skipped, dev and prod included)
#   scripts/deploy-freeze.sh open       deploy day: dev and prod always build when they get a commit or a deploy hook
#   scripts/deploy-freeze.sh normal     afterwards: only dev and prod build, and only when their own folder changed
#
# Uses the token of `bunx vercel login` (never printed, sent through a curl config on stdin).
# Skipped builds are not counted by Vercel's deployment limit, and a skipped build leaves no deployment behind.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AUTH="${VERCEL_AUTH_JSON:-$HOME/Library/Application Support/com.vercel.cli/auth.json}"

FROZEN='exit 0'
OPEN='if [ "$VERCEL_GIT_COMMIT_REF" != "dev" ] && [ "$VERCEL_GIT_COMMIT_REF" != "prod" ]; then exit 0; fi; exit 1'
NORMAL='if [ "$VERCEL_GIT_COMMIT_REF" != "dev" ] && [ "$VERCEL_GIT_COMMIT_REF" != "prod" ]; then exit 0; fi; git diff --quiet HEAD^ HEAD . && exit 0; exit 1'

cmd="${1:-}"
case "$cmd" in status|freeze|open|normal) ;; *) echo "usage: $0 status|freeze|open|normal" >&2; exit 2 ;; esac
# the CLI refreshes an expired token when it runs, so call it once before reading the file
(cd "$ROOT/api" && bunx vercel whoami >/dev/null 2>&1) || true
[ -f "$AUTH" ] || { echo "no Vercel login found: run 'bunx vercel login'" >&2; exit 1; }
TOKEN="$(jq -r '.token // empty' "$AUTH")"
[ -n "$TOKEN" ] || { echo "no token in the Vercel auth file: run 'bunx vercel login'" >&2; exit 1; }

# api METHOD URL [BODY]: prints the response body, fails on an HTTP error.
api() {
  local method="$1" url="$2" body="${3:-}"
  local args=(-sS --fail-with-body --max-time 20 -X "$method")
  [ -n "$body" ] && args+=(-H "Content-Type: application/json" --data "$body")
  printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl "${args[@]}" -K - "$url"
}

rc=0
for p in api web; do
  pj="$ROOT/$p/.vercel/project.json"
  [ -f "$pj" ] || { echo "$p: $pj missing (run 'bunx vercel link' in $p/)" >&2; exit 1; }
  id="$(jq -r .projectId "$pj")"; team="$(jq -r .orgId "$pj")"
  url="https://api.vercel.com/v9/projects/$id?teamId=$team"
  case "$cmd" in
    freeze)   api PATCH "$url" "$(jq -n --arg c "$FROZEN" '{commandForIgnoringBuildStep:$c}')" >/dev/null ;;
    open)     api PATCH "$url" "$(jq -n --arg c "$OPEN" '{commandForIgnoringBuildStep:$c}')" >/dev/null ;;
    normal)   api PATCH "$url" "$(jq -n --arg c "$NORMAL" '{commandForIgnoringBuildStep:$c}')" >/dev/null ;;
  esac
  # always read back: the printed state is what the API holds now, not what we sent
  now="$(api GET "$url" | jq -r '.commandForIgnoringBuildStep // ""')"
  if   [ "$now" = "$FROZEN" ]; then state="FROZEN (no build starts)"
  elif [ "$now" = "$OPEN" ]; then state="OPEN (dev and prod always build)"
  elif [ "$now" = "$NORMAL" ]; then state="normal (dev and prod build when their folder changed)"
  else state="UNKNOWN: $now"; rc=1; fi
  echo "funnel-doctor-$p: $state"
  case "$cmd" in
    freeze)   [ "$now" = "$FROZEN" ] || rc=1 ;;
    open)     [ "$now" = "$OPEN" ] || rc=1 ;;
    normal)   [ "$now" = "$NORMAL" ] || rc=1 ;;
  esac
done
exit $rc
