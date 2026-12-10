"use client";

import { use, useState } from "react";
import { useApi, useClock } from "@/lib/hooks";
import { isPendingFix, type S } from "@/lib/api";
import { fmtDt } from "@/lib/time";
import { Kv, L, Load, Muted, State, Title } from "@/components/bits";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";

const show = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v, null, 2));

function Lookups({ items }: { items: S["Lookup"][] }) {
  const [open, setOpen] = useState(false);
  if (!items.length) return null;
  return (
    <Collapsible open={open} onOpenChange={setOpen} className="mt-1">
      <CollapsibleTrigger className="text-xs text-muted-foreground underline-offset-4 hover:underline">
        {open ? "▾" : "▸"} {items.length} lookup{items.length > 1 ? "s" : ""}
      </CollapsibleTrigger>
      <CollapsibleContent>
        <ul className="mt-2 space-y-3 text-xs">
          {items.map((l, i) => (
            <li key={i}>
              <div>
                <span className="font-semibold">{l.name}</span> <Muted>on</Muted> {l.source_table}
              </div>
              <div className="text-muted-foreground">filter</div>
              <pre className="overflow-x-auto whitespace-pre-wrap break-words">{l.query}</pre>
              <div className="text-muted-foreground">result</div>
              <pre className="max-h-48 overflow-auto whitespace-pre-wrap break-words">{show(l.result)}</pre>
              {l.note && <div className="text-muted-foreground">{l.note}</div>}
            </li>
          ))}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
}

export default function EventPage({ params }: PageProps<"/events/[id]">) {
  const { id } = use(params);
  const { asOf } = useClock();
  const q = useApi<S["EventDetail"]>(`/api/events/${id}`, { as_of: asOf });
  return (
    <>
      <L href="/" className="text-xs text-muted-foreground">
        ← monitor
      </L>
      <div className="mt-2" />
      <Load q={q} rows={8}>
        {(e) => (
          <>
            <Title
              sub={
                <>
                  {e.item_type === "list_import" ? "list import" : "form submission"} · {fmtDt(e.timestamp)}
                </>
              }
            >
              {e.item_id}
            </Title>
            <div className="mb-2 flex items-baseline gap-3 text-base">
              <State v={isPendingFix(e) ? "pending_fix" : e.verdict} />
              {e.cause_id && <span>cause {e.cause_id}</span>}
              {e.incident_id && <L href={`/incidents/${e.incident_id}`}>{e.incident_id}</L>}
            </div>
            {isPendingFix(e) && (
              <div className="mb-2 text-xs text-muted-foreground">
                a seller logged activity, but the status was not moved. The work happened; the record needs fixing. Not an alert.
              </div>
            )}
            <dl className="mb-8 space-y-0.5 text-xs">
              <Kv k="contact">{e.contact_email ?? e.contact_id}</Kv>
              <Kv k="account">{e.account_name ?? "–"}</Kv>
              <Kv k="form">{e.form_name ?? e.form_id ?? "–"}</Kv>
              <Kv k="mql">{e.mql_id ?? "–"}</Kv>
              <Kv k="assigned to">{e.assigned_to ?? "–"}</Kv>
              <Kv k="priority">{e.priority ?? "–"}</Kv>
              <Kv k="window ends">{fmtDt(e.window_end)}</Kv>
            </dl>
            <ol className="space-y-6">
              {e.steps_detail.map((s, n) => (
                <li key={s.step}>
                  <div>
                    <div className={s.status === "failed" ? "font-bold" : "font-semibold"}>
                      {n + 1}. {s.label} <span className="font-normal"><State v={s.status} /></span>
                      {s.at && <span className="ml-2 text-xs font-normal text-muted-foreground">{fmtDt(s.at)}</span>}
                    </div>
                    <dl className="mt-1 space-y-0.5 text-xs">
                      <Kv k="expected">{s.expected}</Kv>
                      <Kv k="observed">{s.observed}</Kv>
                      {s.reason && <Kv k="reason">{s.reason}{s.cause_id && <> <Muted>(cause {s.cause_id})</Muted></>}</Kv>}
                    </dl>
                    <Lookups items={s.lookups ?? []} />
                  </div>
                </li>
              ))}
            </ol>
          </>
        )}
      </Load>
    </>
  );
}
