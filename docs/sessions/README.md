# Sessions

Five workers build in parallel, each in its own git worktree and branch. This (director) session plans, reviews and merges.

| Session | Slug | Brief | Needs from outside |
|---|---|---|---|
| S1 Data and simulator | `s1-data` | [S1.md](S1.md) | nothing |
| S2 Detection | `s2-detection` | [S2.md](S2.md) | nothing |
| S3 Agent and delivery | `s3-agent` | [S3.md](S3.md) | OpenAI, LangSmith, Slack, Resend keys for the live checks (build and test with mocks first) |
| S4 Frontend | `s4-web` | [S4.md](S4.md) | nothing (runs against the mock API) |
| S5 Infra | `s5-infra` | [S5.md](S5.md) | Neon, Vercel, Resend, GitHub secrets (see SETUP.md) |

Open each session with `scripts/worktree.sh <slug>` from the main checkout, then start Claude Code inside the worktree it prints. The prompt for each is in the director session's hand-off message and in each brief's first lines.

Merge order: S1 and S2 first (they unlock real data), S3, then S4 and S5 rebase on `dev`. Integration check on `dev` is the demo script in SPEC section 11.
