"use client";

import { useState } from "react";
import { useQueryState } from "@/lib/hooks";
import { EventBody, EventHeader, EventLoaded } from "@/components/event-detail";
import { IncidentActions, IncidentBody, IncidentHeader, IncidentLoaded } from "@/components/incident-detail";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";

const WIDE = "gap-0 overflow-y-auto [scrollbar-gutter:stable] data-[side=right]:w-full data-[side=right]:sm:w-1/2 data-[side=right]:sm:max-w-none";

/** Right-side panel for one input, carried in the URL as ?event=ID. */
export function EventSheet() {
  const qs = useQueryState();
  const cur = qs.get("event");
  const [last, setLast] = useState(cur);
  if (cur && cur !== last) setLast(cur);
  const id = cur ?? last;
  return (
    <Sheet open={!!cur} onOpenChange={(o) => !o && qs.set({ event: null })}>
      <SheetContent side="right" className={WIDE}>
        <SheetTitle className="sr-only">input {id}</SheetTitle>
        <SheetDescription className="sr-only">everything about this input</SheetDescription>
        <div className="px-5 pb-8 pt-5">
          {id && (
            <EventLoaded id={id}>
              {(e) => (
                <>
                  <div className="pr-8">
                    <EventHeader e={e} />
                  </div>
                  <EventBody key={e.item_id} e={e} />
                </>
              )}
            </EventLoaded>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}

/** Right-side panel for one incident, carried in the URL as ?incident=ID. */
export function IncidentSheet() {
  const qs = useQueryState();
  const cur = qs.get("incident");
  const [last, setLast] = useState(cur);
  if (cur && cur !== last) setLast(cur);
  const id = cur ?? last;
  return (
    <Sheet open={!!cur} onOpenChange={(o) => !o && qs.set({ incident: null })}>
      <SheetContent side="right" className={WIDE}>
        <SheetTitle className="sr-only">incident {id}</SheetTitle>
        <SheetDescription className="sr-only">diagnosis, SLA, deliveries and timeline</SheetDescription>
        <div className="px-5 pb-8 pt-5">
          {id && (
            <IncidentLoaded id={id}>
              {(i) => (
                <>
                  <div className="pr-8">
                    <IncidentHeader i={i} />
                  </div>
                  <div className="mt-7 flex items-center gap-2">
                    <IncidentActions i={i} />
                  </div>
                  <IncidentBody i={i} />
                </>
              )}
            </IncidentLoaded>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
