"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Activity, BarChart3, ListChecks, Server, X } from "lucide-react";
import { ClockCtx, useApi, useClock, useClockState, useHref, useQueryState } from "@/lib/hooks";
import type { S } from "@/lib/api";
import { fmtDt } from "@/lib/time";
import { ActorFooter } from "@/components/actor-dialog";
import { TimeBar } from "@/components/time-bar";
import { Input } from "@/components/ui/input";
import { Breadcrumb, BreadcrumbItem, BreadcrumbLink, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator } from "@/components/ui/breadcrumb";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "Monitor", icon: Activity },
  { href: "/incidents", label: "Incidents", icon: ListChecks },
  { href: "/weekly", label: "Weekly", icon: BarChart3 },
  { href: "/system", label: "System", icon: Server },
];

const ShellCtx = createContext<{ actionsEl: HTMLElement | null }>({ actionsEl: null });

/** Render children into the right-hand side of the top bar (the page's own buttons). */
export function TopActions({ children }: { children: ReactNode }) {
  const { actionsEl } = useContext(ShellCtx);
  return actionsEl ? createPortal(children, actionsEl) : null;
}

/** True once the browser has taken over; false in the server HTML and during hydration. */
const useMounted = () => useSyncExternalStore(() => () => {}, () => true, () => false);

/** Until the browser can read the stored sidebar state, show a still sidebar-shaped placeholder (its width comes from an inline script in the layout). */
export function Shell({ children }: { children: ReactNode }) {
  return useMounted() ? <ShellInner>{children}</ShellInner> : <div aria-hidden className="sb-placeholder fixed inset-y-0 left-0 border-r bg-sidebar" />;
}

function ShellInner({ children }: { children: ReactNode }) {
  const clock = useClockState();
  const [actionsEl, setActionsEl] = useState<HTMLElement | null>(null);
  const [open, setOpen] = useState(() => !document.cookie.split("; ").includes("sidebar_state=false"));
  const [timeOpen, setTimeOpen] = useState(false);

  useEffect(() => {
    if (!timeOpen) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && setTimeOpen(false);
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [timeOpen]);

  return (
    <ClockCtx.Provider value={clock}>
      <ShellCtx.Provider value={{ actionsEl }}>
        <SidebarProvider open={open} onOpenChange={setOpen}>
          <AppSidebar />
          <SidebarInset className="min-w-0">
            <TopBar setActionsEl={setActionsEl} />
            <main className="w-full flex-1 px-4 pb-5 pt-5 sm:px-6">{children}</main>
          </SidebarInset>
        </SidebarProvider>
        {timeOpen && (
          <div className="fixed inset-x-0 bottom-16 z-40 mx-auto w-fit max-w-[calc(100vw-1.5rem)] rounded-none border bg-background p-3 shadow-lg sm:bottom-4">
            <TimeBar />
          </div>
        )}
        <button
          type="button"
          aria-label={timeOpen ? "close time travel" : "open time travel"}
          aria-expanded={timeOpen}
          title="time travel"
          onClick={() => setTimeOpen((o) => !o)}
          className={cn(
            "fixed bottom-4 right-4 z-50 flex size-12 items-center justify-center rounded-full border bg-background shadow-md hover:bg-hover",
            timeOpen && "bg-hover",
          )}
        >
          <Image src="/time-travel.png" alt="" width={40} height={40} className="size-10 rounded-full" />
        </button>
      </ShellCtx.Provider>
    </ClockCtx.Provider>
  );
}

const Logo = ({ className }: { className?: string }) => <Image src="/funnel-doctor-icon.png" alt="" width={42} height={52} className={cn("size-5 object-contain", className)} />;

/** Name and collapse button on one row; collapsed, only the logo icon (it expands the sidebar). */
function Brand() {
  const { state, toggleSidebar } = useSidebar();
  const href = useHref();
  if (state === "collapsed")
    return (
      <button type="button" onClick={toggleSidebar} aria-label="expand sidebar" title="expand sidebar" className="flex size-8 items-center justify-center hover:bg-hover">
        <Logo />
      </button>
    );
  return (
    <div className="flex items-center justify-between gap-2 pl-2">
      <Link href={href("/")} className="flex items-center gap-2 overflow-hidden whitespace-nowrap text-sm font-bold tracking-tight">
        <Logo className="shrink-0" />
        Funnel Doctor
      </Link>
      <SidebarTrigger />
    </div>
  );
}

function AppSidebar() {
  const pathname = usePathname();
  const href = useHref();
  const { asOf, sim } = useClock();
  const inc = useApi<S["IncidentSummary"][]>("/api/incidents", { as_of: asOf });
  const openCount = (inc.data ?? []).filter((i) => i.status === "open" || i.status === "acknowledged").length;
  return (
    <Sidebar collapsible="icon" className="border-r">
      <SidebarHeader className="h-12 justify-center">
        <Brand />
      </SidebarHeader>
      <SidebarContent>
        <SidebarMenu className="px-2">
          {NAV.map((n) => {
            const on = n.href === "/" ? pathname === "/" || pathname.startsWith("/events") : pathname.startsWith(n.href);
            return (
              <SidebarMenuItem key={n.href}>
                <SidebarMenuButton asChild isActive={on} tooltip={n.label}>
                  <Link href={href(n.href)}>
                    <n.icon />
                    <span>{n.label}</span>
                  </Link>
                </SidebarMenuButton>
                {n.href === "/incidents" && openCount > 0 && <SidebarMenuBadge className="text-accent-red">{openCount}</SidebarMenuBadge>}
              </SidebarMenuItem>
            );
          })}
        </SidebarMenu>
      </SidebarContent>
      <SidebarFooter className="px-4 text-[11px] text-muted-foreground group-data-[collapsible=icon]:hidden">
        <div>frontier {sim ? fmtDt(sim.frontier) : "…"}</div>
        <ActorFooter />
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}

function crumbs(pathname: string): { label: string; href?: string }[] {
  const [a, b] = pathname.split("/").filter(Boolean);
  if (!a) return [{ label: "Monitor" }];
  if (a === "events") return [{ label: "Monitor", href: "/" }, { label: decodeURIComponent(b ?? "") }];
  if (a === "incidents") return b ? [{ label: "Incidents", href: "/incidents" }, { label: decodeURIComponent(b) }] : [{ label: "Incidents" }];
  return [{ label: a[0].toUpperCase() + a.slice(1) }];
}

function TopBar({ setActionsEl }: { setActionsEl: (el: HTMLElement | null) => void }) {
  const pathname = usePathname();
  const href = useHref();
  const c = useClock();
  const qs = useQueryState();
  const items = crumbs(pathname);
  const searchable = pathname === "/" || pathname === "/incidents";
  const q = qs.get("q") ?? "";
  const [draft, setDraft] = useState(q);
  const [prevQ, setPrevQ] = useState(q);
  if (q !== prevQ) {
    setPrevQ(q);
    setDraft(q);
  }
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (draft === q) return;
    const t = setTimeout(() => qs.set({ q: draft, offset: null }), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft]);

  useEffect(() => {
    if (!searchable) return;
    const k = (e: KeyboardEvent) => {
      const typing = /^(INPUT|TEXTAREA|SELECT)$/.test((e.target as HTMLElement).tagName);
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !typing)) {
        e.preventDefault();
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [searchable]);

  const frontierDay = c.sim?.frontier.slice(0, 10);
  const travelling = c.explicit && c.day !== frontierDay;

  return (
    <header className="sticky top-0 z-20 flex h-12 items-center gap-2 bg-background/95 px-3 backdrop-blur sm:px-4">
      <Breadcrumb className="min-w-0">
        <BreadcrumbList className="flex-nowrap text-xs sm:text-sm">
          {items.map((it, n) => (
            <BreadcrumbItem key={n} className={cn("min-w-0", n < items.length - 1 && "hidden sm:inline-flex")}>
              {it.href ? (
                <BreadcrumbLink asChild>
                  <Link href={href(it.href)}>{it.label}</Link>
                </BreadcrumbLink>
              ) : (
                <BreadcrumbPage className="truncate font-semibold">{it.label}</BreadcrumbPage>
              )}
              {n < items.length - 1 && <BreadcrumbSeparator className="hidden sm:block" />}
            </BreadcrumbItem>
          ))}
        </BreadcrumbList>
      </Breadcrumb>
      {travelling && (
        <button
          type="button"
          onClick={c.clear}
          title="back to the frontier"
          className="flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-xs hover:bg-hover"
        >
          as of {c.day} <X className="size-3" />
        </button>
      )}
      <div className="mx-auto hidden min-w-0 max-w-md flex-1 sm:block">
        {searchable && (
          <Input
            ref={input}
            type="search"
            name="table-filter"
            autoComplete="off"
            data-1p-ignore
            data-lpignore="true"
            data-bwignore="true"
            data-form-type="other"
            aria-label="search"
            placeholder={pathname === "/" ? "search id, email, form, MQL…   /" : "search id, cause, entity…   /"}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            className="h-8 text-xs md:text-xs"
          />
        )}
      </div>
      <div ref={setActionsEl} className="ml-auto flex shrink-0 items-center gap-2 sm:ml-0" />
    </header>
  );
}
