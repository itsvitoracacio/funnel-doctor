import type { ReactNode } from "react";

/** Content of docs/how-it-works.md, rendered for presenting. Keep in step with that file. */

const H = ({ children }: { children: ReactNode }) => <h2 className="mb-2 mt-10 text-sm font-semibold first:mt-0">{children}</h2>;
const P = ({ children }: { children: ReactNode }) => <p className="mb-3 max-w-4xl leading-relaxed">{children}</p>;
const Ul = ({ children }: { children: ReactNode }) => <ul className="mb-4 max-w-4xl list-disc space-y-2 pl-5 leading-relaxed">{children}</ul>;
const B = ({ children }: { children: ReactNode }) => <b className="font-semibold">{children}</b>;
const Fig = ({ src, alt }: { src: string; alt: string }) => (
  // eslint-disable-next-line @next/next/no-img-element
  <img src={src} alt={alt} className="mb-4 w-full max-w-5xl border border-border" />
);

function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="mb-4 max-w-5xl overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-xs">
        <thead className="text-muted-foreground">
          <tr>
            {head.map((h) => (
              <th key={h} className="border-b border-border py-1.5 pr-4 font-normal">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="align-top">
              {r.map((c, j) => (
                <td key={j} className="border-b border-border/50 py-1.5 pr-4 leading-snug">
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function HowItWorks() {
  return (
    <div className="pt-6">
      <H>1. Seeded mode</H>
      <P>Steps 1 to 4 are system steps. When one fails, the failure is grouped by what explains it and becomes an incident. Steps 5 and 6 are about people, and a failure there stops at the Monitor.</P>
      <Fig src="/how-it-works/figure-seeded.svg" alt="Seeded mode: steps 1 to 4 can fail and lead to a grouped incident, an AI diagnosis and an alert. Failures at steps 5 and 6 only show as unworked, with no incident." />
      <Ul>
        <li>Only a person resolves an incident. One cause keeps one incident for as long as it lasts.</li>
        <li>After a person resolves it, the first new finding of the same group within 30 days opens a breach incident and alerts at once.</li>
        <li>A follow-up in the Slack thread never repeats the first message. It says what changed: still open and for how long, the new count, the SLA that passed.</li>
      </Ul>

      <H>2. The learning method</H>
      <P>Learning mode starts with no known causes. The signal is the outcome: an input the system handled correctly, whose sales window closed, and that sales did not work.</P>
      <Fig src="/how-it-works/figure-method.svg" alt="The learning method: from an unworked input, through the big table, a plain-code scan, a proposer, a backtest and a rater, to the watchlist; the watchlist dismisses a disproved item or promotes it to an incident, which is diagnosed, proposed, approved, confirmed and monitored." />
      <Ul>
        <li><B>The scan.</B> For every value of every allowed column, plain code finds the earliest date from which every input with that value is unworked, with at least 5 inputs after it. A deliberate policy is entirely unworked after its date, so the date comes out exact.</li>
        <li><B>The proposer (M2).</B> It sees the columns grouped by what they describe (account, contact, origin, assignment) and the scan lines. It proposes up to 8 segments, with up to three conditions, value lists and negation, and never dates. It describes each fact once, at the most structural level: a property of an account cannot exist without the account, so the account is more structural than any of its properties.</li>
        <li><B>The backtest.</B> Plain code dates each segment by the same rule. A segment that is not fully unworked after its date goes back once to the proposer with what its worked inputs have in common. Segments that mostly restate another (85% overlap) are dropped, keeping the purest and simplest.</li>
        <li><B>The rater (M3).</B> It rates each segment from 0 to 1 for being a real, deliberate pattern: size, purity, a visible change at the date, simplicity, structure.</li>
        <li><B>The watchlist.</B> A segment rated 0.5 or more is registered with its date and evidence. It does not alert. Every day plain code re-checks it with no model call. It is dismissed at once, with the reason and the input that disproved it, when any input after its start date was worked. It is promoted to an incident at 15 or more unworked inputs, none claimed by an open incident, still entirely unworked. One unworked P1 input is enough for its segment.</li>
        <li><B>After promotion.</B> The incident is diagnosed (M1) and a prevention is proposed from the check catalog, with a backtest. A person approves it, the fix is confirmed, and for 30 days the first new occurrence opens a breach incident and alerts.</li>
        <li><B>Step failures</B> (steps 1 to 4) keep the seeded rules and the catalog. A failure with no known cause runs the same method on the failing inputs.</li>
        <li><B>Opportunities.</B> Inputs with sales activity in the window and no status change are counted per week, with the suggestion to update the status automatically. No alert.</li>
      </Ul>
      <P>Test result (24 weekly replays on the synthetic data, about 4 cents each): the newsletter pattern (starts 30/06) and the tier D pattern (starts 01/07) were both found with the right date, the newsletter between 13/07 and 27/07 and tier D between 27/07 and 05/10 depending on the run. Customers never worked was found by 25/05. Runs vary by weeks, so judge on several.</P>

      <H>Model calls</H>
      <Table
        head={["Call", "Where", "What it receives", "What it returns", "Who checks it"]}
        rows={[
          ["M1", "Every incident", "Incident facts, 5 sample items, lookups, changelog; five read-only tools", "Reason, root cause, probable solution, confidence", "Nobody automatic; traced in LangSmith"],
          ["M2", "Learning mode, segment search", "Column groups and the scan lines; for a refine, the worked inputs inside the segment", "Up to 8 segments as conditions, or a revised condition", "Plain code backtests every segment"],
          ["M3", "Learning mode, rating", "Each segment with its date, counts, share before, overlap", "A rating from 0 to 1 and a reason", "Plain code decides promotion"],
        ]}
      />

      <H>Numbers that decide</H>
      <P>All thresholds are plain code. The models never set them.</P>
      <Table
        head={["Where", "Rule", "Value"]}
        rows={[
          ["Steps 2 to 4", "Grace before a missing row counts as a failure", "15 minutes"],
          ["Steps 5 and 6", "Sales window", "P1 24 hours, P2 5 weekdays"],
          ["1a", "Unmatched submissions on one form", "3 or more in 14 days"],
          ["Generic failures", "Failures of one kind before an incident opens", "15 or more in 28 days"],
          ["Watchlist, entry", "Inputs after the date, entirely unworked", "5 or more"],
          ["Watchlist, entry", "Rating from M3", "0.5 or more"],
          ["Segments", "Overlap above which one restates another", "85%"],
          ["Promotion", "Unclaimed unworked inputs, still entirely unworked", "15 or more (an unworked P1: 1)"],
          ["Dismissal", "Any worked input in the segment after its start date", "1"],
          ["After a fix", "Monitoring window; the first new occurrence alerts", "30 days"],
        ]}
      />

      <H>The big table</H>
      <P>One row per input (1,187 in the replay). On the full data it gives 347 worked, 808 unworked and 32 excluded, the same counts as the app.</P>
      <Ul>
        <li>A submission meets an MQL of the same contact on contact_id. When a contact has several, each submission keeps one MQL: the one it triggered, else the contact&apos;s closest. A column, matched_by, says which rule paired them.</li>
        <li>Activity counts only inside the MQL&apos;s own window. Opportunities count only if created after the MQL. Territory changes are folded to one row per account.</li>
        <li>window_end and outcome use the app&apos;s rules (P1 24 hours, P2 5 weekdays, a status update means worked). Everything is cut off at as_of, so the table can be replayed at any date.</li>
      </Ul>
    </div>
  );
}
