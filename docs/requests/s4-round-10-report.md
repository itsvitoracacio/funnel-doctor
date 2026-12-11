# S4 round 10 report

Scope this round (per the director): items 3, 5 and 6 only.

| # | Item | Status |
|---|---|---|
| 1, 2, 4 | Chart legend, row panel layout, system page expectations | Skipped (not requested). |
| 3 | Remove the Entity line from the incident panel | Done. |
| 5 | Time bar in two groups with a vertical divider | Done. The as-of group and the frontier group each have previous Monday, previous day, date, next day, next Monday. Frontier previous Monday and previous day are disabled; the frontier date input has `min` = the frontier day. Moving the frontier forward (date, next day, next Monday) opens the same advance confirmation as before. The slider, play, speed and "now" sit on a second row. The popover is wider (84rem max) so the groups fit side by side. |
| 6 | Password managers | Done. See attributes below. |

## Search input attributes (Monitor, read from the live DOM)

`type="search"`, `name="table-filter"`, `autocomplete="off"`, `data-1p-ignore`, `data-lpignore="true"`, `data-bwignore="true"`, `data-form-type="other"`. The same single input serves Monitor and Incidents (it lives in the top bar). The column filters are checkbox menus, with no text inputs.

## Not verified

- Incidents page attributes were not read separately (same component).
- Hover and the advance confirmation flow were not exercised in a browser; a capture shows the layout and the disabled states only.
