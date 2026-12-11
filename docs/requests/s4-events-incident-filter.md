# Request: filter `/api/events` by incident

From: S4 (web). To: S2 (API).

The incident panel has an "affected sample" tab that shows 10 of N items. Next to it I want a link that opens the Monitor list with every input of that incident.

`/api/events` has no `incident_id` query param, although `EventSummary.incident_id` exists. For now the link filters by `cause_id`, which is wider: it also catches inputs of the same cause on other entities (other forms, other ADs).

Ask: add `incident_id` (string, optional) to `GET /api/events`, applied together with the other filters. The web will switch the link to `/?incident=ID` once it exists.
