"use client";

import { ChevronDown } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

export type Opt = { v: string; label: string };

/** A table column header that opens a checkbox list. `selected` empty means no filter. */
export function HeaderFilter({ label, options, selected, onChange }: { label: string; options: Opt[]; selected: string[]; onChange: (v: string[]) => void }) {
  const on = selected.length > 0;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          onClick={(e) => e.stopPropagation()}
          className={`-mx-1.5 inline-flex items-center gap-1 px-1.5 py-1 uppercase tracking-wide hover:bg-hover ${on ? "text-foreground" : ""}`}
          aria-label={`filter ${label}`}
        >
          {label}
          {on && <span className="text-[10px] normal-case">({selected.length})</span>}
          <ChevronDown className="size-3" />
        </button>
      </PopoverTrigger>
      <PopoverContent onClick={(e) => e.stopPropagation()}>
        {options.map((o) => {
          const c = selected.includes(o.v);
          return (
            <label key={o.v} className="flex cursor-pointer items-center gap-2 px-2 py-1.5 normal-case tracking-normal text-foreground hover:bg-hover">
              <input type="checkbox" checked={c} onChange={() => onChange(c ? selected.filter((x) => x !== o.v) : [...selected, o.v])} />
              {o.label}
            </label>
          );
        })}
        {on && (
          <button type="button" className="mt-1 w-full px-2 py-1.5 text-left text-muted-foreground hover:bg-hover" onClick={() => onChange([])}>
            clear
          </button>
        )}
      </PopoverContent>
    </Popover>
  );
}

/** Selected values live in the URL as one comma-separated param. */
export const csvParam = (s: string | null | undefined) => (s ? s.split(",").filter(Boolean) : []);
