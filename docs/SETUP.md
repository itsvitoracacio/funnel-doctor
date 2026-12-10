# Setup

## Local development

```bash
scripts/worktree.sh <slug>          # new isolated workspace (worktree + local DB + deps + api/.env)
cd ../funnel-doctor-<slug>/api && uv run uvicorn app.main:app --reload --port 8000
cd ../web && bun run dev            # http://localhost:3000, API at http://localhost:8000
```

Shared secrets go in `~/.config/funnel-doctor/secrets.env` (one `KEY=value` per line). `scripts/worktree.sh` copies them into each worktree's `api/.env`.

## Accounts and keys (one-time)

Do these in order. Nothing here needs to be pasted into a chat: put values in the file named in each step.

### 1. Neon: two databases (dev and prod)

1. Sign up at https://neon.tech (GitHub login is fine).
2. Create a project named `funnel-doctor-dev`. Region: AWS US East 1 (N. Virginia), which is Vercel's default region, so the app and the database sit close together. Postgres 17.
3. Open the project, click **Connect**, switch **Connection pooling** on, copy the connection string (the host contains `-pooler`).
4. Create a second project named `funnel-doctor-prod` the same way and copy its pooled string.
5. Add to `~/.config/funnel-doctor/secrets.env`:
   ```
   NEON_DEV_URL=postgresql://...
   NEON_PROD_URL=postgresql://...
   ```
   Two projects, not two branches of one project, so the instances are separate.

### 2. OpenAI

1. https://platform.openai.com -> **API keys** -> **Create new secret key**, name it `funnel-doctor`.
2. **Settings -> Limits**: set a monthly budget (a few dollars is enough).
3. Add `OPENAI_API_KEY=sk-...` to the secrets file.

### 3. LangSmith

1. Sign up at https://smith.langchain.com.
2. **Settings -> API Keys -> Create API Key** (Personal Access Token).
3. Add `LANGSMITH_API_KEY=lsv2_...` to the secrets file. Projects (`funnel-doctor-dev`, `funnel-doctor-prod`) are created automatically on the first trace.

### 4. Resend (email)

1. Sign up at https://resend.com.
2. **API Keys -> Create API Key**, permission "Sending access".
3. Without a verified domain, Resend only sends from `onboarding@resend.dev` and only to the address you signed up with. That is enough for the demo.
4. Add to the secrets file:
   ```
   RESEND_API_KEY=re_...
   ALERT_EMAIL_TO=<the email you signed up to Resend with>
   ```

### 5. Slack (alerts)

1. Create a free workspace at https://slack.com/get-started#/createnew, named for example `funnel-doctor-demo`.
2. Create the channel `#funnel-doctor-alerts`.
3. https://api.slack.com/apps -> **Create New App** -> **From scratch**, name `Funnel Doctor`, pick the workspace.
4. **OAuth & Permissions -> Bot Token Scopes**: add `chat:write` and `chat:write.public`.
5. **Install to Workspace**, copy the **Bot User OAuth Token** (`xoxb-...`).
6. In Slack, open `#funnel-doctor-alerts` and run `/invite @Funnel Doctor`.
7. Add to the secrets file:
   ```
   SLACK_BOT_TOKEN=xoxb-...
   SLACK_ALERT_CHANNEL=#funnel-doctor-alerts
   ```
8. Optional: invite the panel members to the workspace so they can watch the channel.

### 6. Vercel (hosting)

1. Sign up at https://vercel.com with the same GitHub account that owns the repo.
2. **Add New -> Project -> Import** `funnel-doctor`. Do it twice:
   - Project `funnel-doctor-web`: Root Directory `web`, framework Next.js.
   - Project `funnel-doctor-api`: Root Directory `api`, framework Other.
3. In each project: **Settings -> Git -> Production Branch = `prod`**.
4. Install the CLI and log in (S5 uses it): `bunx vercel login`.
5. Leave environment variables to Session 5, which sets them per environment.

### 7. GitHub Actions secrets (watchdog)

Repo **Settings -> Secrets and variables -> Actions -> New repository secret**: `RESEND_API_KEY`, `ALERT_EMAIL_TO`. The watchdog workflow also needs the API URLs, which Session 5 adds once Vercel assigns them.
