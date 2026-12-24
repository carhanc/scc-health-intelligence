import type { PlannerPlanResponse, PlannerTract } from "@/lib/api";

export function formatCount(n: number): string {
  return Math.round(n).toLocaleString("en-US");
}

/** Whole-number percent of a share, never above 100 or below 0. */
export function percentOf(part: number, whole: number): number {
  if (!(whole > 0)) return 0;
  return Math.max(0, Math.min(100, Math.round((part / whole) * 100)));
}

export function distanceLabel(miles: number): string {
  if (miles === 0.5) return "\u00bd mile";
  if (miles === 1) return "1 mile";
  return `${miles} miles`;
}

export function clinicsLabel(k: number): string {
  return k === 1 ? "1 clinic" : `${k} clinics`;
}

export interface PlanHeadline {
  sentence: string;
  highNeedPercent: number;
  randomPercent: number;
}

/** The one plain-language conclusion at the top of a result. Counts come
 * straight from the stored plan; only the wording is built here. */
export function buildHeadline(plan: PlannerPlanResponse): PlanHeadline {
  const hnPct = percentOf(plan.high_need_population_reached, plan.total_high_need_population);
  const randomPct = percentOf(plan.comparison.random_mean_high_need_reached, plan.total_high_need_population);
  const sentence =
    `${clinicsLabel(plan.k_sites)} at the stops below would put ` +
    `${formatCount(plan.high_need_population_reached)} of the ` +
    `${formatCount(plan.total_high_need_population)} residents in the highest-need neighborhoods ` +
    `(${hnPct}%) within ${distanceLabel(plan.distance_miles)} of a clinic.`;
  return { sentence, highNeedPercent: hnPct, randomPercent: randomPct };
}

export type TractFilter = "left_out" | "reached" | "all";

export function filterTracts(tracts: PlannerTract[], filter: TractFilter): PlannerTract[] {
  if (filter === "left_out") return tracts.filter((t) => t.is_high_need && !t.within_reach);
  if (filter === "reached") return tracts.filter((t) => t.is_high_need && t.within_reach);
  return tracts;
}

function csvCell(value: string | number | boolean | null): string {
  if (value === null) return "";
  const text = String(value);
  return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** CSV of every neighborhood for the current plan. The tract ID is written
 * as text so spreadsheet software cannot drop its leading zero. */
export function tractsToCsv(plan: PlannerPlanResponse): string {
  const header = [
    "Neighborhood",
    "Tract ID",
    "City",
    "Residents",
    `Need score (${plan.lens.label}, 0-100)`,
    "Need rank (1 = highest)",
    "In the highest-need quarter",
    `Within ${distanceLabel(plan.distance_miles)} of a chosen stop`,
    "Nearest chosen stop",
    "Miles to nearest chosen stop (straight line)",
  ];
  const rows = plan.tracts.map((t) =>
    [
      t.name,
      `="${t.tract_geoid_2020}"`,
      t.place,
      t.population,
      t.need_score === null ? null : t.need_score.toFixed(1),
      t.need_rank,
      t.is_high_need ? "Yes" : "No",
      t.within_reach ? "Yes" : "No",
      t.nearest_site_name,
      t.nearest_site_miles === null ? null : t.nearest_site_miles.toFixed(2),
    ]
      .map((v) => (typeof v === "string" && v.startsWith('="') ? v : csvCell(v)))
      .join(","),
  );
  const note =
    "Modeled planning scenario, not a decided plan or a forecast of health outcomes. " +
    "Reach uses straight-line distance from each tract center to existing transit stops.";
  return [header.map(csvCell).join(","), ...rows, "", csvCell(note)].join("\n");
}
