import {
  api,
  ApiError,
  type PlannerOptionsResponse,
  type PlannerPlanResponse,
  type PlannerTract,
} from "./api";

/** The planner's answers are solved ahead of time, so a copy ships with the
 * website (DEC-094, written by scripts/export_clinic_planner_snapshot.py).
 * The data service is asked first; the copy is used only when that service
 * does not have the planner yet, and the page says so. */

export type PlannerOptions = PlannerOptionsResponse & {
  snapshot_release?: string;
};

type ReachRow = [within: boolean, siteId: string | null, miles: number | null];

export interface PlannerSnapshot {
  common: Partial<PlannerPlanResponse>;
  tracts: Omit<
    PlannerTract,
    | "within_reach"
    | "nearest_site_id"
    | "nearest_site_name"
    | "nearest_site_miles"
  >[];
  plans: Record<string, Partial<PlannerPlanResponse> & { reach: ReachRow[] }>;
}

export function unpackPlan(
  snapshot: PlannerSnapshot,
  sites: number,
  miles: number,
): PlannerPlanResponse {
  const stored = snapshot.plans[`${sites}_${miles}`];
  if (!stored) throw new ApiError("That combination isn't stored.", 404);
  const { reach, ...rest } = stored;
  const plan = { ...snapshot.common, ...rest } as Omit<
    PlannerPlanResponse,
    "tracts"
  >;
  const names = new Map(plan.sites.map((s) => [s.site_id, s.name]));
  return {
    ...plan,
    tracts: snapshot.tracts.map((tract, i) => {
      const [within, siteId, distance] = reach[i]!;
      return {
        ...tract,
        within_reach: within,
        nearest_site_id: siteId,
        nearest_site_name: siteId === null ? null : (names.get(siteId) ?? null),
        nearest_site_miles: distance,
      };
    }),
  };
}

async function readFile<T>(name: string): Promise<T> {
  const response = await fetch(
    `/clinic-planner/${encodeURIComponent(name)}.json`,
  );
  if (!response.ok)
    throw new ApiError(
      "The stored planner results couldn't be read.",
      response.status,
    );
  return (await response.json()) as T;
}

/** 404: the service predates the planner. 503: its data release lacks the
 * planner tables. Anything else is a real fault and is not covered up. */
function lacksPlanner(error: unknown): boolean {
  return (
    error instanceof ApiError && (error.status === 404 || error.status === 503)
  );
}

export async function getPlannerOptions(): Promise<PlannerOptions> {
  try {
    return await api.getClinicPlannerOptions();
  } catch (error) {
    if (!lacksPlanner(error)) throw error;
    return readFile<PlannerOptions>("options");
  }
}

export async function getPlannerPlan(
  options: PlannerOptions,
  lens: string,
  sites: number,
  miles: number,
): Promise<PlannerPlanResponse> {
  if (!options.snapshot_release)
    return api.getClinicPlannerPlan(lens, sites, miles);
  return unpackPlan(await readFile<PlannerSnapshot>(lens), sites, miles);
}
