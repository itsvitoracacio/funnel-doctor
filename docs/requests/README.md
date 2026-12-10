# Requests between sessions and the director

Sessions talk to the director through files in this folder, never through chat.

- A session asks by committing `docs/requests/<session>-<topic>.md` on its own branch. The file says what it needs, from whom, and why. A decision you need goes under a heading `## Decision needed`, one line per question, with your recommended answer.
- The director answers in `docs/requests/director-replies.md` on `dev`, one dated entry per request, naming the request file. Before starting new work, rebase on `dev` and read the entries addressed to your session.
- When a request is closed, the director marks it `done` in the replies file. The request file stays as history.
- Requests about files another session owns go to that session through the director, not directly.
