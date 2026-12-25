import { describe, expect, it } from "vitest";
import type { PlannerPlanResponse, PlannerTract } from "@/lib/api";
import {
  buildHeadline,
  clinicsLabel,
  distanceLabel,
  filterTracts,
  percentOf,
  tractsToCsv,
} from "../app/clinics/plan-format";

function tract(over: Partial<PlannerTract>): PlannerTract {
  return {
    tract_geoid_2020: "06085500100",
    name: "Census Tract 5001",
    place: "San Jose",
    population: 1000,
    need_score: 80,
    need_rank: 1,
    is_high_need: true,
    within_reach: false,
    nearest_site_id: "s1",
    nearest_site_name: "Main & 1st",
    nearest_site_miles: 3.2,
    ...over,
  };
}

function plan(over: Partial<PlannerPlanResponse> = {}): PlannerPlanResponse {
  return {
    data_mode: "live",
    run_id: "health_burden__k5__mi2",
    lens: { lens_id: "health_burden", label: "Overall health burden", description: "d", kind: "domain", n_tracts_scored: 3, n_tracts_total: 3 },
    k_sites: 5,
    distance_miles: 2,
    status: "OPTIMAL",
    population_reached: 556022,
    total_population: 1902047,
    high_need_population_reached: 246024,
    total_high_need_population: 452592,
    high_need_tracts_reached: 58,
    high_need_tracts_total: 102,
    sites: [],
    comparison: {
      random_mean_high_need_reached: 154700,
      random_p90_high_need_reached: 194377,
      share_of_random_draws_beaten: 1,
      busiest_stops_high_need_reached: 147157,
      population_first_high_need_reached: 215260,
      population_first_population_reached: 569174,
    },
    tracts: [
      tract({}),
      tract({ tract_geoid_2020: "06085500200", name: "Census Tract 5002", need_rank: 2, within_reach: true, nearest_site_miles: 0.4 }),
      tract({ tract_geoid_2020: "06085500300", name: 'Tract "3", east', need_rank: 3, is_high_need: false, need_score: 40 }),
    ],
    assumptions: [],
    provenance: {
      planner_version: "v1", built_at: "2026-01-01T00:00:00+00:00", distance_method: "straight_line_screening",
      candidate_source: "x", candidate_count: 52, high_need_definition: "top quartile", population_source: "ACS",
      random_draws: 1000, random_seed: 1, source_ids: [], geography: "g", unit: "u", method: "m", quality_note: "q",
    },
    ...over,
  };
}

describe("plan wording and math", () => {
  it("percentOf is bounded and safe on a zero denominator", () => {
    expect(percentOf(246024, 452592)).toBe(54);
    expect(percentOf(5, 0)).toBe(0);
    expect(percentOf(10, 5)).toBe(100);
    expect(percentOf(-1, 5)).toBe(0);
  });

  it("labels distance and clinic counts in plain words", () => {
    expect(distanceLabel(0.5)).toBe("\u00bd mile");
    expect(distanceLabel(1)).toBe("1 mile");
    expect(distanceLabel(3)).toBe("3 miles");
    expect(clinicsLabel(1)).toBe("1 clinic");
    expect(clinicsLabel(8)).toBe("8 clinics");
  });

  it("builds the headline from stored counts without claiming outcomes", () => {
    const h = buildHeadline(plan());
    expect(h.sentence).toBe(
      "5 clinics at the stops below would put 246,024 of the 452,592 residents in the highest-need neighborhoods (54%) within 2 miles of a clinic.",
    );
    expect(h.highNeedPercent).toBe(54);
    expect(h.randomPercent).toBe(34);
    expect(h.sentence).not.toMatch(/served|improve|reduce|save/i);
  });

  it("filters the ranking into left out, reached, and all", () => {
    const p = plan();
    expect(filterTracts(p.tracts, "left_out").map((t) => t.need_rank)).toEqual([1]);
    expect(filterTracts(p.tracts, "reached").map((t) => t.need_rank)).toEqual([2]);
    expect(filterTracts(p.tracts, "all")).toHaveLength(3);
  });

  it("exports a CSV that keeps tract IDs as text and escapes quotes", () => {
    const csv = tractsToCsv(plan());
    const lines = csv.split("\n");
    expect(lines[0]).toContain("Tract ID");
    expect(lines[1]).toContain('="06085500100"');
    expect(csv).toContain('"Tract ""3"", east"');
    expect(csv).toContain("Modeled planning scenario");
    expect(lines.filter((l) => l.startsWith("Census Tract") || l.startsWith('"Tract'))).toHaveLength(3);
  });
});
