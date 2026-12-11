# Texts to review

Every text the app can show for a failure. Edit this file or reply with changes; `{braces}` are values the app fills in. Source: `api/app/pipeline/trace.py`, `api/app/agent/stub.py`, `api/app/engine/grouping.py`.

## Part 1: Diagnosis area of the incident panel

Each incident shows three texts. In seeded mode with the stub agent they come from a fixed table; with the live agent the model writes them from the evidence, so they vary, and the three below are what it is steered toward.

| Cause | Reason | Root cause | Probable solution |
|---|---|---|---|
| 1a | Submissions on the v2 demo and contact forms are not creating MQLs. | The CMS migration rebuilt the forms with new IDs and the MQL rule still matches the v1 IDs. | Add frm_demo_v2 and frm_contact_v2 to the MQL creation rule, then backfill the submissions that were missed. |
| 2b | MQLs are being routed to account directors who have left. | The routing table still points moved accounts at their old AD after the FY27 territory change. | Update the routing table from territory_changes and reassign the open MQLs. |
| 3a | MQL alerts to #mql-emea are not being delivered. | The channel was archived and Slack returns channel_not_found. | Restore or replace the channel and repoint the alert destination. |
| any other (generic, prevention breach) | {n} items failed at step '{step}'. | Unclassified. No known rule explains this failure yet. | Investigate the sample items and add a rule if it recurs. |

Other diagnosis fields: confidence (a number, empty for the stub), source (`template`, `llm` or `cache`), model name, LangSmith trace link.

Incident titles:

| Cause | One item | Several items |
|---|---|---|
| 1a | Submissions on {form} never become MQLs | {n} {v2 } forms never become MQLs |
| 2b | MQLs routed to {AD}, who left the territory | MQLs routed to {n} ADs who left the territory |
| 3a | Alerts to {channel} fail with {error} | Alerts to {n} channels fail with {error} |
| generic | {Step label} keeps failing: {reason code} | same |

A prevention breach title starts with "Prevention breach: ".

## Part 2: Monitor error texts (the "reason" shown per step)

A step with no failure shows no reason. Step labels: Capture, MQL creation, Routing, Notification, Sales activity, Status update.

### MQL creation

- No MQL exists for this submission: {form} created no MQL in the 14 days before this submission, and {n} of its submissions have none: the form no longer feeds MQL creation.
- No MQL, but the form still works: No MQL was created, but {form} still created {n} MQLs in the 14 days before, so it is not a form outage. (adds " The contact uses a free-mail address ({domain})." for free-mail contacts)
- Expected non-MQL (shown as healthy): free-mail submissions stopped creating MQLs after {date}; treated as intentional
- Too recent (shown as healthy): Submitted less than 15 minutes before as_of; the platform still has time to create the MQL.

### Routing

- No routing row (failed): No routing row exists.
- No routing row (too recent): Created less than 15 minutes before as_of; routing may still be running.
- Territory change: Assigned to {old AD}{ and left on {date}}. The territory change {old AD} -> {new AD} took effect on {date}, before this MQL ({date}), but the routing table still sends the account to {old AD}.
- Unassigned queue: Sent to the unassigned queue (routing reason: {reason}): the contact has no account to route by.
- Owner inactive: Assigned to {AD}, who left on {date}, before this MQL.

### Notification

- List import: List imports never post an alert, so the AD was never told about this MQL.
- No row: No alert was logged for this MQL.
- Too recent: Created less than 15 minutes before as_of; the alert may still be on its way.
- Rejected: Slack rejected the alert for {recipient} with {error}. ({error} is for example channel_not_found.)

### Sales activity

- Window open (healthy): The response window is open until {date} UTC.
- Failed: Nobody logged work on this contact by {date} UTC.

### Status update

- Window open (healthy): The response window is open until {date} UTC.
- Late: The window closed at {date} UTC; the weekly report counts it as not worked.
- Never: The status never moved off MQL by {date} UTC.
- Work done, status not updated (appended to Late or Never): An AD did log work on the contact: the work was done but the status was not updated.

### Skipped steps and checks

- Any step after a missing MQL: No MQL exists for this input, so {step} cannot be evaluated.
- Check not live yet: No check yet.
- A learned check that fires shows the reason its template wrote (about 14 templates, learning mode only).
