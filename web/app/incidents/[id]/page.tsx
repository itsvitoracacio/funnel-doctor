import { redirect } from "next/navigation";

/** Incidents have no page of their own any more: old links open the panel on the list. */
export default async function IncidentPage({ params }: PageProps<"/incidents/[id]">) {
  const { id } = await params;
  redirect(`/incidents?incident=${encodeURIComponent(id)}`);
}
