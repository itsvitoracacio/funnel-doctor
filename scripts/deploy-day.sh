#!/usr/bin/env bash
# The single deploy, one step per command. The order and the go/no-go points are in docs/deploy-day.md.
#
#   scripts/deploy-day.sh check                 read-only: tools, secrets by name, branch heads, freeze state
#   scripts/deploy-day.sh open                  Vercel: dev and prod always build (deploy-freeze.sh open)
#   scripts/deploy-day.sh db <dev|prod>         Neon: scripts/db.sh setup (reload source tables, migrate, oracle views)
#   scripts/deploy-day.sh detection <mode> [dev|prod|both]   Vercel: DETECTION_MODE=<seeded|learning> on the API project (default both)
#   scripts/deploy-day.sh deploy <dev|prod>     Vercel: deploy hook on both projects, then wait until the new commit serves
#   scripts/deploy-day.sh backfill <dev|prod>   Neon: reset, then advance with deliver=false, from a local API (see docs/deploy-day.md)
#   scripts/deploy-day.sh verify <dev|prod>     deep health must answer 200; prints env, version and the database
#   scripts/deploy-day.sh watchdog              GitHub: repoint DEV_API_URL / PROD_API_URL, run the watchdog once, read its result
#   scripts/deploy-day.sh shots <dev|prod>      Interceptor: one screenshot per deployed page, paths printed
#   scripts/deploy-day.sh normal                Vercel: back to "build only when the project's folder changed"
#
# Variables:
#   DRY_RUN=1            steps that touch Vercel, Neon or GitHub print what they would do; local steps still run
#   REHEARSE_DB=<url>    db and backfill use this local Postgres instead of Neon (APP_ENV=local, stub agent)
#   CONFIRM_PROD=yes     required for every step that writes to prod
#   DETECTION_MODE       passed to the local API during backfill (default: whatever `detection` set, else seeded)
#   BACKFILL_TO          end of the backfill (default: dev 2026-10-09T00:00:00Z, prod 2026-08-06T00:00:00Z = demo start)
#   AGENT_MODE           agent during backfill (default live; stub when REHEARSE_DB is set)
#   AUTO_APPROVE=1       send auto_approve=true with the advance (learning mode replay)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SECRETS="${FUNNEL_SECRETS:-$HOME/.config/funnel-doctor/secrets.env}"
TEAM_SLUG="${VERCEL_TEAM_SLUG:-vitors-projects-eb8f3cc9}"
CAPTURE="${CAPTURE_SH:-$HOME/.claude/skills/Interceptor/Tools/Capture.sh}"
DRY_RUN="${DRY_RUN:-0}"

sec() { grep "^$1=" "$SECRETS" | head -1 | cut -d= -f2-; }
say() { printf '%s\n' "$*"; }
die() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }
ext() { if [ "$DRY_RUN" = 1 ]; then say "  would run: $*"; return 0; fi; "$@"; }   # touches Vercel, Neon or GitHub
env_arg() { case "${1:-}" in dev|prod) ;; *) die "usage: $0 $cmd <dev|prod>" ;; esac; }
prod_gate() { [ "$1" != prod ] || [ "${CONFIRM_PROD:-}" = yes ] || die "prod step: Vitor's yes first, then rerun with CONFIRM_PROD=yes"; }

api_url() { [ "$1" = prod ] && echo "https://funnel-doctor-api.vercel.app" || echo "https://funnel-doctor-api-git-dev-${TEAM_SLUG}.vercel.app"; }
web_url() { [ "$1" = prod ] && echo "https://funnel-doctor-web.vercel.app" || echo "https://funnel-doctor-web-git-dev-${TEAM_SLUG}.vercel.app"; }
db_url()  { if [ -n "${REHEARSE_DB:-}" ]; then echo "$REHEARSE_DB"; else sec "NEON_$(echo "$1" | tr a-z A-Z)_URL"; fi; }
db_name() { psql "$1" -Atc "select current_database()" 2>/dev/null || echo "(unreachable)"; }

# Vercel REST call with the CLI's token (refreshed by running the CLI once); never printed.
vtoken() {
  (cd "$ROOT/api" && bunx vercel whoami >/dev/null 2>&1) || true
  jq -r '.token // empty' "${VERCEL_AUTH_JSON:-$HOME/Library/Application Support/com.vercel.cli/auth.json}"
}
vapi() { # METHOD PATH [BODY]
  local args=(-sS --fail-with-body --max-time 30 -X "$1")
  [ -n "${3:-}" ] && args+=(-H "Content-Type: application/json" --data "$3")
  printf 'header = "Authorization: Bearer %s"\n' "$(vtoken)" | curl "${args[@]}" -K - "https://api.vercel.com$2"
}
pid()  { jq -r .projectId "$ROOT/$1/.vercel/project.json"; }
team() { jq -r .orgId "$ROOT/$1/.vercel/project.json"; }

cmd="${1:-}"; arg="${2:-}"
case "$cmd" in

check)
  for t in jq gh psql uv bun curl git; do command -v "$t" >/dev/null && say "ok   tool $t" || die "missing tool $t"; done
  for k in NEON_DEV_URL NEON_PROD_URL OPENAI_API_KEY LANGSMITH_API_KEY RESEND_API_KEY ALERT_EMAIL_TO SLACK_BOT_TOKEN SLACK_ALERT_CHANNEL; do
    [ -n "$(sec "$k")" ] && say "ok   secret $k is set" || die "secret $k missing in $SECRETS"
  done
  [ -x "$CAPTURE" ] || [ -f "$CAPTURE" ] && say "ok   Capture.sh found" || die "Capture.sh not found at $CAPTURE"
  gh auth status >/dev/null 2>&1 && say "ok   gh logged in" || die "gh not logged in"
  git -C "$ROOT" fetch -q origin
  for b in dev prod; do say "ok   origin/$b = $(git -C "$ROOT" rev-parse --short=7 "origin/$b")"; done
  if [ "$DRY_RUN" = 1 ]; then say "skip Vercel freeze state and plan (DRY_RUN)"; else
    plan="$(vapi GET "/v2/teams/$(team api)" | jq -r '.billing.plan // "unknown"')"
    [ "$plan" = pro ] && say "ok   Vercel plan: pro" || die "Vercel plan is '$plan', not pro: upgrade first (docs/deploy-day.md step 0)"
    "$ROOT/scripts/deploy-freeze.sh" status
  fi ;;

open)    ext "$ROOT/scripts/deploy-freeze.sh" open ;;
normal)  ext "$ROOT/scripts/deploy-freeze.sh" normal ;;

db)
  env_arg "$arg"; prod_gate "$arg"; url="$(db_url "$arg")"; [ -n "$url" ] || die "no database url for $arg"
  say "database: $(if [ "$DRY_RUN" = 1 ] && [ -z "${REHEARSE_DB:-}" ]; then echo "(Neon $arg, not contacted)"; else db_name "$url"; fi)"
  if [ -n "${REHEARSE_DB:-}" ] || [ "$DRY_RUN" != 1 ]; then "$ROOT/scripts/db.sh" setup "$url"
  else say "  would run: scripts/db.sh setup <NEON_$(echo "$arg" | tr a-z A-Z)_URL>"; fi ;;

detection)
  case "$arg" in seeded|learning) ;; *) die "usage: $0 detection <seeded|learning> [dev|prod|both]" ;; esac
  which="${3:-both}"; case "$which" in dev|prod|both) ;; *) die "third argument is dev, prod or both" ;; esac
  [ "$which" = dev ] || prod_gate prod
  for e in dev prod; do
    [ "$which" = both ] || [ "$which" = "$e" ] || continue
    if [ "$DRY_RUN" = 1 ]; then say "  would run: vercel env add DETECTION_MODE=$arg on funnel-doctor-api [$e]"; continue; fi
    if [ "$e" = prod ]; then printf %s "$arg" | (cd "$ROOT/api" && bunx vercel env add DETECTION_MODE --environment production --force --yes >/dev/null)
    else printf %s "$arg" | (cd "$ROOT/api" && bunx vercel env add DETECTION_MODE --environment preview --git-branch dev --force --yes >/dev/null); fi
    say "set  DETECTION_MODE=$arg [$e]"
  done ;;

deploy)
  env_arg "$arg"; prod_gate "$arg"; branch="$arg"
  git -C "$ROOT" fetch -q origin; head="$(git -C "$ROOT" rev-parse "origin/$branch")"; short="${head:0:7}"
  say "deploying origin/$branch = $short"
  if [ "$DRY_RUN" = 1 ]; then
    for p in api web; do say "  would run: create deploy hook (ref $branch) on funnel-doctor-$p, POST it, wait for READY on $short, delete the hook"; done
    say "  would run: until $(api_url "$arg")/api/health reports version $short"; exit 0
  fi
  for p in api web; do
    r="$(vapi POST "/v1/projects/$(pid $p)/deploy-hooks?teamId=$(team $p)" "$(jq -n --arg n "deploy-day-$branch" --arg r "$branch" '{name:$n,ref:$r}')")" \
      || die "could not create the deploy hook on $p; make one in the dashboard (Settings, Git, Deploy Hooks, branch $branch) and export DEPLOY_HOOK_$(echo $p | tr a-z A-Z)_URL"
    h="$(jq -r --arg n "deploy-day-$branch" '[.link.deployHooks[]? | select(.name==$n)][-1].url // empty' <<<"$r")"
    [ "$p" = api ] && [ -n "${DEPLOY_HOOK_API_URL:-}" ] && h="$DEPLOY_HOOK_API_URL"
    [ "$p" = web ] && [ -n "${DEPLOY_HOOK_WEB_URL:-}" ] && h="$DEPLOY_HOOK_WEB_URL"
    printf -v "hid_$p" %s "$(jq -r --arg n "deploy-day-$branch" '[.link.deployHooks[]? | select(.name==$n)][-1].id // empty' <<<"$r")"
    [ -n "$h" ] || die "no hook url in the API answer for $p; make one in the dashboard and export DEPLOY_HOOK_$(echo $p | tr a-z A-Z)_URL"
    curl -sS --fail --max-time 30 -X POST "$h" >/dev/null && say "triggered funnel-doctor-$p"
  done
  rc=0
  for p in api web; do
    for i in $(seq 1 60); do   # 15 minutes
      st="$(vapi GET "/v6/deployments?projectId=$(pid $p)&teamId=$(team $p)&limit=10" | jq -r --arg h "$head" '[.deployments[] | select(.meta.githubCommitSha==$h)][0].state // "NONE"')"
      case "$st" in READY) say "ok   funnel-doctor-$p READY on $short"; break ;; ERROR|CANCELED) say "FAIL funnel-doctor-$p $st"; rc=1; break ;; esac
      sleep 15
    done
    [ "$st" = READY ] || rc=1
  done
  for p in api web; do hid="hid_$p"; [ -n "${!hid:-}" ] && { vapi DELETE "/v2/projects/$(pid $p)/deploy-hooks/${!hid}?teamId=$(team $p)" >/dev/null 2>&1 || true; }; done
  v="$(curl -sS --max-time 20 "$(api_url "$arg")/api/health" | jq -r .version)"
  [ "$v" = "$short" ] && say "ok   $(api_url "$arg")/api/health version $v" || { say "FAIL health version $v, expected $short"; rc=1; }
  exit $rc ;;

backfill)
  env_arg "$arg"; prod_gate "$arg"; url="$(db_url "$arg")"; [ -n "$url" ] || die "no database url for $arg"
  to="${BACKFILL_TO:-$([ "$arg" = prod ] && echo 2026-08-06T00:00:00Z || echo 2026-10-09T00:00:00Z)}"
  if [ "$DRY_RUN" = 1 ] && [ -z "${REHEARSE_DB:-}" ]; then
    say "  would run: local API on Neon $arg (APP_ENV=$arg, DELIVERY_MODE=dry_run), POST /api/sim/reset, one POST /api/sim/advance to $to with deliver=false"; exit 0
  fi
  port=$([ "$arg" = prod ] && echo 10111 || echo 10110); base="http://127.0.0.1:$port"; log="$(mktemp "${TMPDIR:-/tmp}/deploy-day-api.XXXXXX")"
  if [ -n "${REHEARSE_DB:-}" ]; then appenv=local; agent="${AGENT_MODE:-stub}"; else appenv="$arg"; agent="${AGENT_MODE:-live}"; fi
  ! curl -sf --max-time 2 "$base/api/health" >/dev/null 2>&1 || die "something already answers on $base: stop it first (a leftover backfill server?)"
  (
    cd "$ROOT/api"
    export DATABASE_URL="$url" APP_ENV="$appenv" AGENT_MODE="$agent" DELIVERY_MODE=dry_run
    [ -n "${DETECTION_MODE:-}" ] && export DETECTION_MODE
    if [ -z "${REHEARSE_DB:-}" ]; then
      export OPENAI_API_KEY="$(sec OPENAI_API_KEY)" LANGSMITH_API_KEY="$(sec LANGSMITH_API_KEY)" LANGSMITH_TRACING=true LANGSMITH_PROJECT="funnel-doctor-$arg"
    fi
    exec uv run --no-sync uvicorn app.main:app --host 127.0.0.1 --port "$port"
  ) >"$log" 2>&1 &
  srv=$!; trap 'pkill -P "$srv" 2>/dev/null || true; kill "$srv" 2>/dev/null || true; wait "$srv" 2>/dev/null || true' EXIT
  for i in $(seq 1 40); do curl -sf "$base/api/health" >/dev/null 2>&1 && break; sleep 1; done
  curl -sf "$base/api/health" >/dev/null || { cat "$log" >&2; die "local API did not start"; }
  say "local API up (detection=${DETECTION_MODE:-seeded}, auto_approve=${AUTO_APPROVE:-0}, agent=$agent, database $(db_name "$url")); log $log"
  curl -sS --fail --max-time 120 -X POST "$base/api/sim/reset" >/dev/null && say "reset"
  body="$(jq -n --arg to "$to" --argjson ap "$([ "${AUTO_APPROVE:-0}" = 1 ] && echo true || echo false)" '{to:$to,deliver:false} + (if $ap then {auto_approve:true} else {} end)')"
  want="$(jq -nr --arg t "$to" '$t|fromdateiso8601 - 2')"
  # one advance only: a second call while it runs deadlocks. If the call is cut, poll the frontier instead of calling again.
  curl -sS --max-time 7200 -X POST "$base/api/sim/advance" -H 'Content-Type: application/json' -d "$body" >/dev/null || say "advance call ended early; polling the frontier"
  last=""; same=0
  while :; do
    f="$(curl -sS --max-time 30 "$base/api/sim" | jq -r .frontier)"
    [ "$(jq -nr --arg f "$f" '$f|sub("\\.[0-9]+";"")|fromdateiso8601')" -ge "$want" ] && break
    if [ "$f" = "$last" ]; then same=$((same+1)); else same=0; last="$f"; fi
    [ $same -ge 12 ] && die "frontier stuck at $f for 2 minutes; see $log"
    sleep 10
  done
  say "frontier $f"
  say "incidents: $(curl -sS "$base/api/incidents" | jq length)" ;;

verify)
  env_arg "$arg"; a="$(api_url "$arg")"
  if [ "$DRY_RUN" = 1 ]; then say "  would run: POST $a/api/health/deep?source=manual (must be 200), GET /api/health, GET $(web_url "$arg")/"; exit 0; fi
  code="$(curl -sS --max-time 30 -o /tmp/deploy-day-deep.json -w '%{http_code}' -X POST "$a/api/health/deep?source=manual")"
  jq -c '{ok,env:.checks.env,checks:(.checks|map_values(.ok))}' /tmp/deploy-day-deep.json 2>/dev/null || cat /tmp/deploy-day-deep.json
  [ "$code" = 200 ] || die "deep health $code"
  [ "$(jq -r .checks.env.app_env /tmp/deploy-day-deep.json)" = "$arg" ] || die "env.app_env is not $arg"
  say "ok   deep health 200 on $arg; version $(curl -sS --max-time 20 "$a/api/health" | jq -r .version); web $(curl -sS -o /dev/null -w '%{http_code}' --max-time 30 "$(web_url "$arg")/")" ;;

watchdog)
  prod_gate prod
  ext gh variable set DEV_API_URL --body "$(api_url dev)"
  ext gh variable set PROD_API_URL --body "$(api_url prod)"
  ext gh workflow run watchdog.yml
  if [ "$DRY_RUN" = 1 ]; then say "  would run: wait for the run, require conclusion success"; exit 0; fi
  sleep 8; rid="$(gh run list --workflow watchdog.yml --limit 1 --json databaseId -q '.[0].databaseId')"
  gh run watch "$rid" --exit-status >/dev/null && say "ok   watchdog run $rid succeeded" || die "watchdog run $rid failed" ;;

shots)
  env_arg "$arg"; w="$(web_url "$arg")"; a="$(api_url "$arg")"
  iid="$(curl -sS --max-time 30 "$a/api/incidents" | jq -r '.[0].id // empty')"
  eid="$(curl -sS --max-time 30 "$a/api/events?limit=1" | jq -r '.items[0].id // empty')"
  pages=("/" "/incidents" "/system" "/weekly"); [ -n "$iid" ] && pages+=("/incidents/$iid"); [ -n "$eid" ] && pages+=("/events/$eid")
  for p in "${pages[@]}"; do
    if [ "$DRY_RUN" = 1 ]; then say "  would run: Capture.sh $w$p"; else printf '%s  %s\n' "$p" "$(bash "$CAPTURE" "$w$p")"; fi
  done ;;

*) sed -n '2,23p' "$0"; exit 2 ;;
esac
