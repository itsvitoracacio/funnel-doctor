"use client";

import type * as React from "react";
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
          className={`flex w-full items-center gap-1 px-4 py-2 text-left uppercase tracking-wide ${on ? "text-foreground" : ""}`}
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

/** Sticky header cell: stays under the top bar while the page scrolls; the whole cell takes the hover color. */
const TH = "sticky top-12 z-10 whitespace-nowrap bg-background p-0 text-left font-normal hover:bg-hover";

/** A plain header cell. */
export function Th({ children, className = "" }: { children?: React.ReactNode; className?: string }) {
  return (
    <th className={`${TH} ${className}`}>
      <div className="px-4 py-2">{children}</div>
    </th>
  );
}

/** A header cell holding a HeaderFilter, which fills the whole cell. */
export function ThFilter(props: Parameters<typeof HeaderFilter>[0]) {
  return (
    <th className={TH}>
      <HeaderFilter {...props} />
    </th>
  );
}
