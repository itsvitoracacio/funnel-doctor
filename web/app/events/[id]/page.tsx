"use client";

import { use } from "react";
import { EventBody, EventHeader, EventLoaded } from "@/components/event-detail";

export default function EventPage({ params }: PageProps<"/events/[id]">) {
  const { id } = use(params);
  return (
    <div className="max-w-3xl">
      <EventLoaded id={id}>
        {(e) => (
          <>
            <EventHeader e={e} />
            <EventBody e={e} />
          </>
        )}
      </EventLoaded>
    </div>
  );
}
