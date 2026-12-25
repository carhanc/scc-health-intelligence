"use client";

import { useCallback, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Card,
  DataModeBadge,
  ErrorState,
  LoadingRegion,
  SegmentedControl,
  SkeletonText,
} from "@scc-health/ui";
import { ApiError } from "@/lib/api";
import { getPlannerOptions, getPlannerPlan } from "@/lib/planner-snapshot";
import { setQuery } from "@/lib/url-state";
import { useSourcesById } from "@/lib/use-sources";
import { TaskPageHeader } from "../task-page-header";
import { ClinicMap } from "./clinic-map";
import {
  ComparisonBars,
  MethodNotes,
  SiteList,
  TractRanking,
} from "./plan-parts";
import {
  buildHeadline,
  clinicsLabel,
  distanceLabel,
  formatCount,
} from "./plan-format";

function CopyLink() {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(window.location.href);
          setCopied(true);
          window.setTimeout(() => setCopied(false), 2000);
        } catch {
          setCopied(false);
        }
      }}
      className="text-sm font-medium text-[var(--color-interactive)] hover:underline"
    >
      {copied ? "Link copied" : "Copy a link to this plan"}
    </button>
  );
}

export function ClinicsClient() {
  const searchParams = useSearchParams();
  const sourcesById = useSourcesById();

  const options = useQuery({
    queryKey: ["clinic-planner", "options"],
    queryFn: getPlannerOptions,
    retry: 1,
    staleTime: 10 * 60 * 1000,
  });
  const opts = options.data;

  const lensParam = searchParams.get("lens");
  const lensId = opts
    ? opts.lenses.some((l) => l.lens_id === lensParam)
      ? lensParam!
      : opts.default_lens
    : null;
  const sitesParam = Number(searchParams.get("sites"));
  const sites = opts
    ? opts.site_counts.includes(sitesParam)
      ? sitesParam
      : opts.default_sites
    : null;
  const milesParam = Number(searchParams.get("miles"));
  const miles = opts
    ? opts.distances_miles.includes(milesParam)
      ? milesParam
      : opts.default_miles
    : null;

  const update = useCallback(
    (updates: Record<string, string>) => {
      const params = new URLSearchParams(searchParams.toString());
      for (const [k, v] of Object.entries(updates)) params.set(k, v);
      setQuery("/clinics", params, "replace");
    },
    [searchParams],
  );

  const plan = useQuery({
    queryKey: ["clinic-planner", "plan", lensId, sites, miles],
    queryFn: () => getPlannerPlan(opts!, lensId!, sites!, miles!),
    enabled: !!lensId && sites !== null && miles !== null,
    retry: 1,
    placeholderData: (previous) => previous,
  });

  const selectedLens = opts?.lenses.find((l) => l.lens_id === lensId);
  return (
    <div className="mx-auto max-w-[var(--container-max)] px-4 py-8 sm:px-6 lg:px-10 lg:py-12">
      <TaskPageHeader
        title="Evaluate mobile clinics"
        purpose="Choose how many clinics and who they should prioritize. See who would be within reach, and which high-need neighborhoods would still be left out."
        status={opts ? <DataModeBadge mode={opts.data_mode} /> : undefined}
      />
      <p className="mt-2 max-w-2xl text-xs text-[var(--color-text-tertiary)]">
        A planning scenario to explore, not a decided plan. It does not predict
        visits, savings, or health outcomes.
        {opts?.snapshot_release &&
          ` Results were calculated ahead of time from data release ${opts.snapshot_release}.`}
      </p>

      {options.isLoading && (
        <div className="mt-6">
          <LoadingRegion label="Loading the mobile clinic planner">
            <SkeletonText lines={6} />
          </LoadingRegion>
        </div>
      )}

      {options.isError && (
        <div className="mt-6 max-w-2xl">
          <ErrorState
            title="The planner couldn't load"
            description={
              options.error instanceof ApiError
                ? options.error.message
                : "Couldn't reach the data service. Try again in a moment."
            }
            action={{
              label: "Try again",
              onClick: () => void options.refetch(),
            }}
            secondaryAction={{
              label: "See the fixed mobile service scenarios",
              href: "/access-lab?tab=scenarios",
            }}
          />
        </div>
      )}

      {opts && lensId && sites !== null && miles !== null && (
        <div className="mt-6 grid gap-8 lg:grid-cols-[320px_1fr]">
          <aside
            aria-label="Plan settings"
            className="space-y-6 lg:sticky lg:top-24 lg:self-start"
          >
            <div>
              <label
                htmlFor="lens"
                className="block text-sm font-semibold text-[var(--color-text-primary)]"
              >
                1. Who should clinics prioritize?
              </label>
              <select
                id="lens"
                value={lensId}
                onChange={(e) => update({ lens: e.target.value })}
                className="mt-2 w-full rounded-[var(--radius-md)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] px-3 py-2 text-sm text-[var(--color-text-primary)]"
              >
                {opts.lenses.map((l) => (
                  <option key={l.lens_id} value={l.lens_id}>
                    {l.label}
                  </option>
                ))}
              </select>
              {selectedLens && (
                <p className="mt-2 text-xs text-[var(--color-text-secondary)]">
                  {selectedLens.description}
                </p>
              )}
            </div>

            <div>
              <label
                htmlFor="sites"
                className="block text-sm font-semibold text-[var(--color-text-primary)]"
              >
                2. How many clinics?
              </label>
              <select
                id="sites"
                value={sites}
                onChange={(e) => update({ sites: e.target.value })}
                className="mt-2 w-full rounded-[var(--radius-md)] border border-[var(--color-border-strong)] bg-[var(--color-surface)] px-3 py-2 text-sm text-[var(--color-text-primary)]"
              >
                {opts.site_counts.map((k) => (
                  <option key={k} value={k}>
                    {clinicsLabel(k)}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <p
                id="reach-label"
                className="text-sm font-semibold text-[var(--color-text-primary)]"
              >
                3. How far will people go?
              </p>
              <div className="mt-2">
                <SegmentedControl
                  label="Distance people will travel to a clinic"
                  value={String(miles)}
                  onChange={(v) => update({ miles: v })}
                  options={opts.distances_miles.map((m) => ({
                    value: String(m),
                    label: distanceLabel(m),
                  }))}
                />
              </div>
              <p className="mt-2 text-xs text-[var(--color-text-secondary)]">
                Straight-line distance from the center of each neighborhood.
                About a mile is a short bus ride; a half mile is a short walk.
              </p>
            </div>

            <CopyLink />
          </aside>

          <div
            className="min-w-0 space-y-8"
            aria-live="polite"
            aria-busy={plan.isFetching}
          >
            {plan.isError && (
              <ErrorState
                title="That combination couldn't load"
                description={
                  plan.error instanceof ApiError
                    ? plan.error.message
                    : "Couldn't reach the data service."
                }
                action={{
                  label: "Try again",
                  onClick: () => void plan.refetch(),
                }}
              />
            )}
            {!plan.data && plan.isLoading && (
              <LoadingRegion label="Loading the plan">
                <SkeletonText lines={8} />
              </LoadingRegion>
            )}
            {plan.data && (
              <PlanResult
                plan={plan.data}
                sourcesById={sourcesById}
                stale={plan.isPlaceholderData}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function PlanResult({
  plan,
  sourcesById,
  stale,
}: {
  plan: import("@/lib/api").PlannerPlanResponse;
  sourcesById: ReturnType<typeof useSourcesById>;
  stale: boolean;
}) {
  const headline = buildHeadline(plan);
  const leftOut = plan.high_need_tracts_total - plan.high_need_tracts_reached;
  return (
    <div className={`space-y-8 ${stale ? "opacity-60" : ""}`}>
      <Card as="section">
        <p className="text-xs font-medium uppercase tracking-wide text-[var(--color-text-tertiary)]">
          {plan.lens.label} &middot; {clinicsLabel(plan.k_sites)} &middot;
          within {distanceLabel(plan.distance_miles)}
        </p>
        <h2 className="mt-2 text-xl font-semibold leading-snug text-[var(--color-text-primary)]">
          {headline.sentence}
        </h2>
        <dl className="mt-4 grid gap-4 sm:grid-cols-3">
          <div>
            <dt className="text-xs text-[var(--color-text-secondary)]">
              Highest-need residents within reach
            </dt>
            <dd className="text-lg font-semibold tabular-nums">
              {formatCount(plan.high_need_population_reached)}
              <span className="block text-xs font-normal text-[var(--color-text-tertiary)]">
                of {formatCount(plan.total_high_need_population)}
              </span>
            </dd>
          </div>
          <div>
            <dt className="text-xs text-[var(--color-text-secondary)]">
              All residents within reach
            </dt>
            <dd className="text-lg font-semibold tabular-nums">
              {formatCount(plan.population_reached)}
              <span className="block text-xs font-normal text-[var(--color-text-tertiary)]">
                of {formatCount(plan.total_population)}
              </span>
            </dd>
          </div>
          <div>
            <dt className="text-xs text-[var(--color-text-secondary)]">
              Highest-need neighborhoods left out
            </dt>
            <dd className="text-lg font-semibold tabular-nums">
              {leftOut}
              <span className="block text-xs font-normal text-[var(--color-text-tertiary)]">
                of {plan.high_need_tracts_total} neighborhoods
              </span>
            </dd>
          </div>
        </dl>
        <p className="mt-3 text-xs text-[var(--color-text-secondary)]">
          &ldquo;Highest need&rdquo; means{" "}
          {plan.provenance.high_need_definition}. Residents are counted once
          even if two clinics reach them.
        </p>
      </Card>

      <ClinicMap plan={plan} />
      <ComparisonBars plan={plan} />
      <SiteList plan={plan} />
      <TractRanking plan={plan} />
      <MethodNotes plan={plan} sourcesById={sourcesById} />
    </div>
  );
}
