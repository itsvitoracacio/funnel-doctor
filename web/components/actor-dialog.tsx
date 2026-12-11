"use client";

import { useState } from "react";
import { setActor, useActor } from "@/lib/actor";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";

/** Sidebar footer line "you: NAME · edit", plus the dialog that asks for the name on first load. */
export function ActorFooter() {
  const actor = useActor();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const required = actor === "";
  const open = required || editing;
  const save = () => {
    if (!draft.trim()) return;
    setActor(draft);
    setEditing(false);
  };
  return (
    <>
      <div className="flex items-center gap-1.5 group-data-[collapsible=icon]:hidden">
        <span className="min-w-0 truncate">you: {actor || "…"}</span>
        <button
          type="button"
          className="underline underline-offset-4 hover:text-foreground"
          onClick={() => {
            setDraft(actor ?? "");
            setEditing(true);
          }}
        >
          edit
        </button>
      </div>
      <Dialog open={open} onOpenChange={(o) => !o && !required && setEditing(false)}>
        <DialogContent
          onEscapeKeyDown={(e) => required && e.preventDefault()}
          onInteractOutside={(e) => required && e.preventDefault()}
          onOpenAutoFocus={(e) => {
            e.preventDefault();
            (e.currentTarget as HTMLElement).querySelector("input")?.focus();
          }}
        >
          <DialogTitle className="text-sm font-semibold">{required ? "What should I call you?" : "Your name"}</DialogTitle>
          <DialogDescription className="mt-1.5 text-xs text-muted-foreground">
            Acknowledge, resolve, approve, reject and confirm are recorded under this name. It stays in this browser.
          </DialogDescription>
          <form
            className="mt-4 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              save();
            }}
          >
            <Input aria-label="your name" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="name" className="h-8 text-xs md:text-xs" maxLength={60} />
            <Button type="submit" size="sm" disabled={!draft.trim()}>
              save
            </Button>
            {!required && (
              <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
                cancel
              </Button>
            )}
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
