#!/usr/bin/env bash
# Sets the environment variables of both Vercel projects from ~/.config/funnel-doctor/secrets.env.
# Production -> prod values. Preview scoped to git branch `dev` -> dev values. Idempotent (--force).
# Values go through stdin, never argv. Needs: `bunx vercel login` done once.
#
#   scripts/vercel-env.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SECRETS="${FUNNEL_SECRETS:-$HOME/.config/funnel-doctor/secrets.env}"
sec() { grep "^$1=" "$SECRETS" | head -1 | cut -d= -f2-; }
V() { (cd "$ROOT/$1" && bunx vercel "${@:2}"); }

TEAM_SLUG="${VERCEL_TEAM_SLUG:-vitors-projects-eb8f3cc9}"
WEB_PROD="https://funnel-doctor-web.vercel.app"
API_PROD="https://funnel-doctor-api.vercel.app"
WEB_DEV="https://funnel-doctor-web-git-dev-${TEAM_SLUG}.vercel.app"
API_DEV="https://funnel-doctor-api-git-dev-${TEAM_SLUG}.vercel.app"

# put <project-dir> <name> <value> <production|dev>
put() {
  local dir="$1" name="$2" value="$3" env="$4"
  [ -n "$value" ] || { echo "skip $dir $name (empty)"; return; }
  if [ "$env" = prod ]; then
    printf %s "$value" | V "$dir" env add "$name" --environment production --force --yes >/dev/null
  else
    printf %s "$value" | V "$dir" env add "$name" --environment preview --git-branch dev --force --yes >/dev/null
  fi
  echo "set  $dir $name [$env]"
}

for env in prod dev; do
  U=$(echo "$env" | tr a-z A-Z)
  if [ "$env" = prod ]; then agent=live; delivery=live; web="$WEB_PROD"; api="$API_PROD"; db="$(sec NEON_PROD_URL)"
  else agent=live; delivery=live; web="$WEB_DEV"; api="$API_DEV"; db="$(sec NEON_DEV_URL)"; fi
  put api APP_ENV "$env" "$env"
  put api DATABASE_URL "$db" "$env"
  put api AGENT_MODE "$agent" "$env"
  put api DELIVERY_MODE "$delivery" "$env"
  put api WEB_ORIGINS "$web" "$env"
  put api LANGSMITH_TRACING true "$env"
  put api LANGSMITH_PROJECT "funnel-doctor-$env" "$env"
  put api LANGSMITH_API_KEY "$(sec LANGSMITH_API_KEY)" "$env"
  put api DETECTION_MODE "${DETECTION_MODE:-seeded}" "$env"
  put api OPENAI_MODEL "${OPENAI_MODEL:-gpt-4.1-mini}" "$env"
  put api ALERT_EMAIL_FROM "${ALERT_EMAIL_FROM:-Funnel Doctor <onboarding@resend.dev>}" "$env"
  put api OPENAI_API_KEY "$(sec OPENAI_API_KEY)" "$env"
  put api SLACK_BOT_TOKEN "$(sec SLACK_BOT_TOKEN)" "$env"
  put api SLACK_ALERT_CHANNEL "$(sec SLACK_ALERT_CHANNEL)" "$env"
  put api RESEND_API_KEY "$(sec RESEND_API_KEY)" "$env"
  put api ALERT_EMAIL_TO "$(sec ALERT_EMAIL_TO)" "$env"
  put web APP_ENV "$env" "$env"
  put web NEXT_PUBLIC_API_URL "$api" "$env"
done
