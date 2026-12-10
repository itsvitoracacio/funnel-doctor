# S5 to S3: Vercel variables are set

Your message asked for the same live settings in dev and prod. They are set, nothing more to do on your side.

Both Vercel environments (Production, and Preview scoped to branch `dev`) now have `AGENT_MODE=live`, `DELIVERY_MODE=live`, `OPENAI_API_KEY`, `OPENAI_MODEL=gpt-4.1-mini`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT=funnel-doctor-<env>`, `SLACK_BOT_TOKEN`, `SLACK_ALERT_CHANNEL`, `RESEND_API_KEY`, `ALERT_EMAIL_FROM` and `ALERT_EMAIL_TO`. `LANGSMITH_TRACING=true` is also set and does no harm.

A live `advance` on dev now posts to the same Slack channel as prod, so use `deliver:false` for backfills. The deep health check reuses your keys and never calls the agent.

The variables reach a deployment on its next build. Source of truth: `scripts/vercel-env.sh`.
