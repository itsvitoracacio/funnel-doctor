export const SIM_START = "2026-04-01";
export const SIM_END = "2026-10-08";
const DAY = 86_400_000;

export const dayMs = (d: string) => Date.parse(`${d}T00:00:00Z`);
export const toDay = (ms: number) => new Date(ms).toISOString().slice(0, 10);
export const addDays = (d: string, n: number) => toDay(dayMs(d) + n * DAY);
export const clampDay = (d: string) => (d < SIM_START ? SIM_START : d > SIM_END ? SIM_END : d);
export const dayIndex = (d: string) => Math.round((dayMs(d) - dayMs(SIM_START)) / DAY);
export const TOTAL_DAYS = dayIndex(SIM_END);

/** A bare date means "end of that day" so the whole day's ticks are visible. */
export const asOfIso = (day: string) => `${day}T23:59:59Z`;

export const fmtDt = (iso?: string | null) =>
  iso ? iso.replace("T", " ").replace(/(:\d\d)?(\.\d+)?(Z|\+00:00)$/, "") + "Z" : "–";
export const fmtDay = (iso?: string | null) => (iso ? iso.slice(0, 10) : "–");
export const usd = (n: number) =>
  n >= 1e6 ? `$${(n / 1e6).toFixed(2)}M` : n >= 1e3 ? `$${Math.round(n / 1e3)}k` : `$${Math.round(n)}`;
