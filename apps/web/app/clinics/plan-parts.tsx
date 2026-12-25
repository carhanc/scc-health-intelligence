"use client";

import { useState } from "react";
import { Badge, Card, SegmentedControl } from "@scc-health/ui";
import type { PlannerPlanResponse, PlannerProvenance, SourceStatusEntry } from "@/lib/api";
import { SourceCitationLine } from "../source-citation";
import {
  distanceLabel,
  filterTracts,
  formatCount,
  percentOf,
  tractsToCsv,
  type TractFilter,
} from "./plan-format";

/** Optimized plan vs three simple alternatives, on the same measure, as
 * labeled bars with the numbers written out (never bars alone). */
export function ComparisonBars({ plan }: { plan: PlannerPlanResponse }) {
  const total = plan.total_high_need_population;
  const c = plan.comparison;
  const rows = [
    { key: "plan", label: "These stops", value: plan.high_need_population_reached, strong: true },
    { key: "pop", label: "Stops chosen only to reach the most people", value: c.population_first_high_need_reached },
    { key: "busy", label: plan.k_sites === 1 ? "The single busiest transit stop" : `The ${plan.k_sites} busiest transit stops`, value: c.busiest_stops_high_need_reached },
    { key: "rand", label: "Stops picked at random (average)", value: c.random_mean_high_need_reached },
  ];
  const beaten = c.share_of_random_draws_beaten >= 1 ? 100 : Math.floor(c.share_of_random_draws_beaten * 100);
  return (
    <section aria-labelledby="compare-heading">
      <h2 id="compare-heading" className="text-lg font-semibold text-[var(--color-text-primary)]">
        How this compares with simpler choices
      </h2>
      <p className="mt-1 text-sm text-[var(--color-text-secondary)]">
        Share of the {formatCount(total)} highest-need residents within {distanceLabel(plan.distance_miles)} of a clinic.
      </p>
      <ul className="mt-3 space-y-3">
        {rows.map((r) => {
          const pct = percentOf(r.value, total);
          return (
            <li key={r.key}>
              <div className="flex items-baseline justify-between gap-3 text-sm">
                <span className={r.strong ? "font-semibold text-[var(--color-text-primary)]" : "text-[var(--color-text-secondary)]"}>
                  {r.label}
                </span>
                <span className="tabular-nums text-[var(--color-text-primary)]">
                  {pct}% <span className="text-[var(--color-text-tertiary)]">({formatCount(r.value)})</span>
                </span>
              </div>
              <div className="mt-1 h-2.5 w-full rounded-full bg-[var(--color-border)]" aria-hidden="true">
                <div
                  className={`h-2.5 rounded-full ${r.strong ? "bg-[var(--color-interactive)]" : "bg-[var(--color-text-tertiary)]"}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-xs text-[var(--color-text-secondary)]">
        These stops reach more high-need residents than {beaten === 100 ? "all" : `${beaten}% of`}{" "}
        {formatCount(plan.provenance.random_draws)} random placements of the same number of clinics.
        {plan.k_sites >= 10 && plan.distance_miles >= 3
          ? " With this many clinics and this much reach, almost any placement covers most of the county, so the difference is small."
          : ""}
      </p>
    </section>
  );
}

export function SiteList({ plan }: { plan: PlannerPlanResponse }) {
  return (
    <section aria-labelledby="sites-heading">
      <h2 id="sites-heading" className="text-lg font-semibold text-[var(--color-text-primary)]">
        Where the clinics would go
      </h2>
      <p className="mt-1 text-sm text-[var(--color-text-secondary)]">
        Existing transit stops, numbered in the order that adds the most high-need residents. These are stops to
        evaluate, not confirmed locations.
      </p>
      <ol className="mt-3 divide-y divide-[var(--color-border)] rounded-[var(--radius-lg)] border border-[var(--color-border)] bg-[var(--color-surface)]">
        {plan.sites.map((s) => (
          <li key={s.site_id} className="flex gap-3 px-4 py-3">
            <span
              aria-hidden="true"
              className="mt-0.5 inline-flex h-6 w-6 flex-none items-center justify-center rounded-full bg-[#12241f] text-xs font-semibold text-white"
            >
              {s.visit_order}
            </span>
            <div className="min-w-0 text-sm">
              <p className="font-medium text-[var(--color-text-primary)]">
                <span className="sr-only">Stop {s.visit_order}: </span>
                {s.name}
                {s.nearest_place ? <span className="font-normal text-[var(--color-text-secondary)]">, {s.nearest_place}</span> : null}
              </p>
              <p className="mt-0.5 text-[var(--color-text-secondary)]">
                {s.unique_high_need_population_reached > 0 ? (
                  <>
                    Adds {formatCount(s.unique_high_need_population_reached)} highest-need residents that no other
                    chosen stop reaches, out of {formatCount(s.unique_population_reached)} residents only this stop
                    reaches.
                  </>
                ) : (
                  <>
                    Reaches {formatCount(s.unique_population_reached)} residents that no other chosen stop reaches,
                    mostly in neighborhoods with moderate need.
                  </>
                )}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

const PAGE = 15;

export function TractRanking({ plan }: { plan: PlannerPlanResponse }) {
  const [filter, setFilter] = useState<TractFilter>("left_out");
  const [shown, setShown] = useState(PAGE);
  const rows = filterTracts(plan.tracts, filter);
  const visible = rows.slice(0, shown);

  function download() {
    const blob = new Blob([tractsToCsv(plan)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `mobile-clinic-plan-${plan.lens.lens_id}-${plan.k_sites}-clinics-${plan.distance_miles}-miles.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <section aria-labelledby="ranking-heading">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="ranking-heading" className="text-lg font-semibold text-[var(--color-text-primary)]">
            Neighborhoods ranked by need
          </h2>
          <p className="mt-1 max-w-2xl text-sm text-[var(--color-text-secondary)]">
            Highest need first, for {plan.lens.label.toLowerCase()}. Start with the neighborhoods this plan would still
            leave out.
          </p>
        </div>
        <button
          type="button"
          onClick={download}
          className="rounded-[var(--radius-md)] border border-[var(--color-border-strong)] px-3 py-1.5 text-sm font-medium text-[var(--color-interactive)] hover:bg-[var(--color-surface-muted,#f3f5f4)]"
        >
          Download all {plan.tracts.length} as CSV
        </button>
      </div>
      <div className="mt-3">
        <SegmentedControl<TractFilter>
          label="Which neighborhoods to list"
          value={filter}
          onChange={(v) => {
            setFilter(v);
            setShown(PAGE);
          }}
          options={[
            { value: "left_out", label: `Highest need, left out (${filterTracts(plan.tracts, "left_out").length})` },
            { value: "reached", label: `Highest need, within reach (${filterTracts(plan.tracts, "reached").length})` },
            { value: "all", label: `All ${plan.tracts.length}` },
          ]}
        />
      </div>
      {rows.length === 0 ? (
        <p className="mt-4 text-sm text-[var(--color-text-secondary)]">
          No neighborhoods match. Every highest-need neighborhood is within reach under this plan.
        </p>
      ) : (
        <div
          role="region"
          aria-label="Ranked neighborhoods table, scrolls sideways on small screens"
          tabIndex={0}
          className="mt-3 overflow-x-auto rounded-[var(--radius-lg)] border border-[var(--color-border)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--color-interactive)]"
        >
          <table className="w-full min-w-[560px] border-collapse text-left text-sm">
            <caption className="sr-only">
              Neighborhoods ranked from highest to lowest need, with whether each is within{" "}
              {distanceLabel(plan.distance_miles)} of a chosen clinic stop.
            </caption>
            <thead className="bg-[var(--color-surface-muted,#f3f5f4)] text-xs text-[var(--color-text-secondary)]">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium">Rank</th>
                <th scope="col" className="px-3 py-2 font-medium">Neighborhood</th>
                <th scope="col" className="px-3 py-2 font-medium">Need score (0 to 100)</th>
                <th scope="col" className="px-3 py-2 font-medium">Residents</th>
                <th scope="col" className="px-3 py-2 font-medium">Within reach?</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-border)] bg-[var(--color-surface)]">
              {visible.map((t) => (
                <tr key={t.tract_geoid_2020}>
                  <td className="px-3 py-2 tabular-nums">{t.need_rank ?? "n/a"}</td>
                  <td className="px-3 py-2">
                    <span className="font-medium text-[var(--color-text-primary)]">{t.name}</span>
                    {t.place ? <span className="text-[var(--color-text-secondary)]">, {t.place}</span> : null}
                  </td>
                  <td className="px-3 py-2 tabular-nums">{t.need_score === null ? "n/a" : t.need_score.toFixed(1)}</td>
                  <td className="px-3 py-2 tabular-nums">{t.population === null ? "n/a" : formatCount(t.population)}</td>
                  <td className="px-3 py-2">
                    {t.within_reach ? (
                      <Badge tone="success">Yes</Badge>
                    ) : (
                      <span>
                        <Badge tone="caution">No</Badge>
                        {t.nearest_site_miles !== null && t.nearest_site_name ? (
                          <span className="mt-1 block text-xs text-[var(--color-text-secondary)]">
                            Nearest chosen stop: {t.nearest_site_miles.toFixed(1)} mi away ({t.nearest_site_name})
                          </span>
                        ) : null}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {rows.length > shown && (
        <button
          type="button"
          onClick={() => setShown((n) => n + PAGE)}
          className="mt-3 text-sm font-medium text-[var(--color-interactive)] hover:underline"
        >
          Show {Math.min(PAGE, rows.length - shown)} more ({rows.length - shown} remaining)
        </button>
      )}
    </section>
  );
}

export function MethodNotes({
  plan,
  sourcesById,
}: {
  plan: PlannerPlanResponse;
  sourcesById: Map<string, SourceStatusEntry>;
}) {
  const p: PlannerProvenance = plan.provenance;
  const built = new Date(p.built_at);
  const builtText = Number.isNaN(built.getTime())
    ? p.built_at
    : built.toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });
  return (
    <section aria-labelledby="notes-heading">
      <h2 id="notes-heading" className="text-lg font-semibold text-[var(--color-text-primary)]">
        What this does and does not tell you
      </h2>
      <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-[var(--color-text-secondary)]">
        {plan.assumptions.map((a) => (
          <li key={a}>{a}</li>
        ))}
      </ul>
      <Card className="mt-4">
        <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">Sources and method</h3>
        <dl className="mt-2 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[10rem_1fr]">
          <dt className="text-[var(--color-text-secondary)]">Candidate stops</dt>
          <dd>
            <SourceCitationLine sourceId="vta_gtfs" fallbackText="Santa Clara Valley Transportation Authority (GTFS)" sourcesById={sourcesById} />
            <span className="block text-xs text-[var(--color-text-secondary)]">{p.candidate_source}</span>
          </dd>
          <dt className="text-[var(--color-text-secondary)]">Residents counted</dt>
          <dd>
            <SourceCitationLine sourceId="acs_5year_b01003" fallbackText="U.S. Census Bureau, American Community Survey" sourcesById={sourcesById} />
            <span className="block text-xs text-[var(--color-text-secondary)]">{p.population_source}</span>
          </dd>
          <dt className="text-[var(--color-text-secondary)]">Need score</dt>
          <dd>
            {plan.lens.label}: {plan.lens.description}
            <span className="block text-xs text-[var(--color-text-secondary)]">
              Published scores for all {plan.lens.n_tracts_total} neighborhoods; see the Data page for each input's source and date.
            </span>
          </dd>
          <dt className="text-[var(--color-text-secondary)]">Geography and unit</dt>
          <dd>{p.geography}. {p.unit}.</dd>
          <dt className="text-[var(--color-text-secondary)]">Method</dt>
          <dd>{p.method}</dd>
          <dt className="text-[var(--color-text-secondary)]">Distance</dt>
          <dd>Straight-line screening estimate ({p.distance_method.replace(/_/g, " ")}), not travel time.</dd>
          <dt className="text-[var(--color-text-secondary)]">Computed</dt>
          <dd>{builtText}. Every combination is solved ahead of time with fixed settings, so the same choices always show the same result.</dd>
          <dt className="text-[var(--color-text-secondary)]">Quality note</dt>
          <dd>{p.quality_note}</dd>
        </dl>
      </Card>
    </section>
  );
}
