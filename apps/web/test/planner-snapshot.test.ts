import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import {
  unpackPlan,
  type PlannerOptions,
  type PlannerSnapshot,
} from "@/lib/planner-snapshot";

const dir = join(__dirname, "../public/clinic-planner");
const read = <T>(name: string) =>
  JSON.parse(readFileSync(join(dir, name), "utf8")) as T;
const options = read<PlannerOptions>("options.json");

describe("bundled planner results", () => {
  it("names the data release they came from", () => {
    expect(options.snapshot_release).toMatch(/^prod-\d{8}T\d{6}Z$/);
  });

  it("has a file for every priority lens", () => {
    const files = readdirSync(dir).filter((f) => f !== "options.json");
    expect(files.sort()).toEqual(
      options.lenses.map((l) => `${l.lens_id}.json`).sort(),
    );
  });

  it("rebuilds every combination with complete, consistent neighborhoods", () => {
    for (const lens of options.lenses) {
      const snapshot = read<PlannerSnapshot>(`${lens.lens_id}.json`);
      for (const sites of options.site_counts) {
        for (const miles of options.distances_miles) {
          const plan = unpackPlan(snapshot, sites, miles);
          expect(plan.sites.length).toBeLessThanOrEqual(sites);
          expect(plan.tracts.length).toBeGreaterThan(400);
          const reachedHighNeed = plan.tracts.filter(
            (t) => t.is_high_need && t.within_reach,
          ).length;
          expect(reachedHighNeed).toBe(plan.high_need_tracts_reached);
        }
      }
    }
  });

  it("reproduces the headline scenario", () => {
    const plan = unpackPlan(read<PlannerSnapshot>("health_burden.json"), 5, 2);
    expect(Math.round(plan.high_need_population_reached)).toBe(246024);
    expect(Math.round(plan.total_high_need_population)).toBe(452592);
  });
});
