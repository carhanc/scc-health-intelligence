"""Precomputed mobile-clinic planning grid.

The Access Lab already shows six hand-picked siting scenarios. This module
solves the same maximal-covering-location model (OR-Tools CP-SAT, see
`location_allocation.py`) across a whole grid of choices a planner would
want to vary, so the site can answer "what if we place N clinics, reaching
within M miles, prioritizing X?" with a stored, auditable result and no
live solving (DEC-051 keeps OR-Tools out of the API).

Grid axes:
  * priority lens: which need score weights the objective (the existing
    health-burden domain used by the six scenarios, plus the eight named
    priority scenarios from the Prioritize page);
  * number of sites (k);
  * reach distance in miles (straight-line screening, DEC-024).

For every grid cell the module also records two honest comparison points
so a reader can tell whether the optimizer is adding anything:
  * the same number of stops chosen at random (seeded, many draws);
  * the same number of the busiest transit stops.
and a "population-first" solution (ignores need, maximizes people reached)
evaluated against the same high-need definition.

Everything here is a modeled scenario configuration. Coverage is never
converted into avoided ED visits, dollars saved, or health outcomes
(docs/03_ANALYTICS_METHODS.md section 13.4, CLAUDE.md).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from functools import partial

from scc_health_pipeline.optimization.location_allocation import (
    CandidateSite,
    DemandPoint,
    run_maximal_covering_location,
)
from scc_health_pipeline.routing.straight_line import haversine_miles

GRID_K_SITES: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 8, 10, 12, 15)
GRID_MILES: tuple[float, ...] = (0.5, 1.0, 2.0, 3.0)
HIGH_NEED_PERCENTILE = 75.0
RANDOM_DRAWS = 1000
RANDOM_SEED = 20260101
SOLVER_TIME_LIMIT_SECONDS = 20.0
PLANNER_VERSION = "clinic_planner_v1"


@dataclass(frozen=True)
class Lens:
    """One way of deciding which communities count as most in need."""

    lens_id: str
    label: str
    description: str
    kind: str  # "domain" or "scenario"


@dataclass
class CellResult:
    """Everything stored about one (lens, k, miles) cell."""

    lens_id: str
    k_sites: int
    distance_miles: float
    status: str
    objective_value: float | None
    selected_site_ids: list[str]
    total_population: float
    total_high_need_population: float
    population_covered: float
    high_need_population_covered: float
    covered_tracts: set[str]
    high_need_tracts: set[str]
    # comparison points (all measured on this lens's high-need set)
    random_mean_high_need_covered: float
    random_p90_high_need_covered: float
    share_of_random_draws_beaten: float
    busiest_stops_high_need_covered: float
    population_first_high_need_covered: float
    population_first_population_covered: float
    # per-selected-site contribution, in recommended order
    site_order: list[str] = field(default_factory=list)
    site_unique_population: dict[str, float] = field(default_factory=dict)
    site_unique_high_need: dict[str, float] = field(default_factory=dict)
    nearest_selected: dict[str, tuple[str, float]] = field(default_factory=dict)


def high_need_tracts(
    demand: list[DemandPoint], percentile: float = HIGH_NEED_PERCENTILE
) -> set[str]:
    """Tracts at or above the percentile cutoff of need weight. Same
    definition `run_maximal_covering_location` uses internally, so the
    "high-need" population here matches the figure the existing scenarios
    report (asserted in the unit tests)."""
    values = sorted(d.need_weight for d in demand)
    index = min(len(values) - 1, int((percentile / 100.0) * len(values)))
    cutoff = values[index]
    return {d.tract_geoid_2020 for d in demand if d.need_weight >= cutoff}


def coverage_sets(
    sites: list[CandidateSite], demand: list[DemandPoint], miles: float
) -> list[set[int]]:
    """For each candidate site, the set of demand indices within `miles`
    (straight-line). One matrix per distance, reused across every lens
    and every k."""
    return [
        {i for i, d in enumerate(demand) if haversine_miles(d.lat, d.lon, s.lat, s.lon) <= miles}
        for s in sites
    ]


def _covered_union(site_indices: list[int], by_site: list[set[int]]) -> set[int]:
    covered: set[int] = set()
    for j in site_indices:
        covered |= by_site[j]
    return covered


def evaluate_selection(
    site_indices: list[int],
    by_site: list[set[int]],
    demand: list[DemandPoint],
    high_need_idx: set[int],
) -> tuple[float, float]:
    """(population covered, high-need population covered) for a site set."""
    covered = _covered_union(site_indices, by_site)
    pop = sum(demand[i].population for i in covered)
    hn = sum(demand[i].population for i in covered if i in high_need_idx)
    return pop, hn


def _contribution_key(
    j: int,
    covered: set[int],
    by_site: list[set[int]],
    demand: list[DemandPoint],
    high_need_idx: set[int],
) -> tuple[float, float, int]:
    """Sort key for greedy ordering: more new high-need residents first, then
    more new residents overall, then lower site index for a stable tie-break."""
    fresh = by_site[j] - covered
    high_need = sum(demand[i].population for i in fresh if i in high_need_idx)
    everyone = sum(demand[i].population for i in fresh)
    return (-high_need, -everyone, j)


def order_sites_by_contribution(
    selected: list[int],
    by_site: list[set[int]],
    demand: list[DemandPoint],
    high_need_idx: set[int],
) -> list[int]:
    """Greedy order: first the site reaching the most high-need residents
    on its own, then whichever adds the most beyond what is already
    reached, and so on. Ties break by site index so the order is stable.
    This is a presentation order ("start here"), not a second solve."""
    remaining = list(selected)
    covered: set[int] = set()
    ordered: list[int] = []
    while remaining:
        best = min(
            remaining,
            key=partial(
                _contribution_key,
                covered=covered,
                by_site=by_site,
                demand=demand,
                high_need_idx=high_need_idx,
            ),
        )
        ordered.append(best)
        covered |= by_site[best]
        remaining.remove(best)
    return ordered


def unique_contributions(
    ordered: list[int],
    by_site: list[set[int]],
    demand: list[DemandPoint],
    high_need_idx: set[int],
) -> tuple[dict[int, float], dict[int, float]]:
    """Residents reached by exactly one selected site (so removing that
    site would lose them), total and high-need."""
    count: dict[int, int] = {}
    for j in ordered:
        for i in by_site[j]:
            count[i] = count.get(i, 0) + 1
    unique_pop: dict[int, float] = {}
    unique_hn: dict[int, float] = {}
    for j in ordered:
        only = [i for i in by_site[j] if count[i] == 1]
        unique_pop[j] = sum(demand[i].population for i in only)
        unique_hn[j] = sum(demand[i].population for i in only if i in high_need_idx)
    return unique_pop, unique_hn


def random_baseline(
    k: int,
    n_sites: int,
    by_site: list[set[int]],
    demand: list[DemandPoint],
    high_need_idx: set[int],
    optimizer_high_need: float,
    draws: int = RANDOM_DRAWS,
    seed: int = RANDOM_SEED,
) -> tuple[float, float, float]:
    """Mean and 90th-percentile high-need population reached by `k`
    randomly chosen candidate sites, and the share of draws the optimizer
    strictly beats. Seeded: identical on every run."""
    rng = random.Random(f"{seed}:{k}:{n_sites}")
    k = min(k, n_sites)
    results: list[float] = []
    for _ in range(draws):
        pick = rng.sample(range(n_sites), k)
        _, hn = evaluate_selection(pick, by_site, demand, high_need_idx)
        results.append(hn)
    results.sort()
    mean = sum(results) / len(results)
    p90 = results[min(len(results) - 1, int(0.9 * len(results)))]
    beaten = sum(1 for r in results if r < optimizer_high_need) / len(results)
    return mean, p90, beaten


def nearest_selected_site(
    demand: list[DemandPoint], sites: list[CandidateSite], selected: list[int]
) -> dict[str, tuple[str, float]]:
    """For each tract, the closest chosen site and the straight-line miles
    to it. Empty if nothing was selected."""
    out: dict[str, tuple[str, float]] = {}
    if not selected:
        return out
    for d in demand:
        best_id = ""
        best = float("inf")
        for j in selected:
            dist = haversine_miles(d.lat, d.lon, sites[j].lat, sites[j].lon)
            if dist < best:
                best, best_id = dist, sites[j].site_id
        out[d.tract_geoid_2020] = (best_id, best)
    return out


def solve_cell(
    lens_id: str,
    k: int,
    miles: float,
    sites: list[CandidateSite],
    demand: list[DemandPoint],
    by_site: list[set[int]],
    population_first: tuple[list[int], str],
) -> CellResult:
    """Solve one (lens, k, miles) cell and attach its comparison points.

    `population_first` is the (site indices, status) of the need-blind
    solution for this k and distance, solved once per (k, miles) by the
    caller and evaluated here against this lens's high-need set."""
    site_pos = {s.site_id: j for j, s in enumerate(sites)}
    high_need_ids = high_need_tracts(demand)
    high_need_idx = {i for i, d in enumerate(demand) if d.tract_geoid_2020 in high_need_ids}
    total_pop = sum(d.population for d in demand)
    total_hn = sum(demand[i].population for i in high_need_idx)

    result = run_maximal_covering_location(
        sites,
        demand,
        k_sites=k,
        distance_threshold_miles=miles,
        time_limit_seconds=SOLVER_TIME_LIMIT_SECONDS,
        deterministic=True,
    )
    pf_sites, _ = population_first
    pf_pop, pf_hn = evaluate_selection(pf_sites, by_site, demand, high_need_idx)

    if result.status not in ("OPTIMAL", "FEASIBLE"):
        return CellResult(
            lens_id=lens_id,
            k_sites=k,
            distance_miles=miles,
            status=result.status,
            objective_value=None,
            selected_site_ids=[],
            total_population=total_pop,
            total_high_need_population=total_hn,
            population_covered=0.0,
            high_need_population_covered=0.0,
            covered_tracts=set(),
            high_need_tracts=high_need_ids,
            random_mean_high_need_covered=0.0,
            random_p90_high_need_covered=0.0,
            share_of_random_draws_beaten=0.0,
            busiest_stops_high_need_covered=0.0,
            population_first_high_need_covered=pf_hn,
            population_first_population_covered=pf_pop,
        )

    selected = sorted(site_pos[s] for s in result.selected_sites)
    ordered = order_sites_by_contribution(selected, by_site, demand, high_need_idx)
    unique_pop, unique_hn = unique_contributions(ordered, by_site, demand, high_need_idx)
    covered_idx = _covered_union(selected, by_site)
    pop_cov, hn_cov = evaluate_selection(selected, by_site, demand, high_need_idx)
    mean_r, p90_r, beaten = random_baseline(
        k, len(sites), by_site, demand, high_need_idx, optimizer_high_need=hn_cov
    )
    # `sites` arrives ordered busiest-first, so the first k are the busiest stops.
    _, busiest_hn = evaluate_selection(
        list(range(min(k, len(sites)))), by_site, demand, high_need_idx
    )
    return CellResult(
        lens_id=lens_id,
        k_sites=k,
        distance_miles=miles,
        status=result.status,
        objective_value=result.objective_value,
        selected_site_ids=[sites[j].site_id for j in ordered],
        total_population=total_pop,
        total_high_need_population=total_hn,
        population_covered=pop_cov,
        high_need_population_covered=hn_cov,
        covered_tracts={demand[i].tract_geoid_2020 for i in covered_idx},
        high_need_tracts=high_need_ids,
        random_mean_high_need_covered=mean_r,
        random_p90_high_need_covered=p90_r,
        share_of_random_draws_beaten=beaten,
        busiest_stops_high_need_covered=busiest_hn,
        population_first_high_need_covered=pf_hn,
        population_first_population_covered=pf_pop,
        site_order=[sites[j].site_id for j in ordered],
        site_unique_population={sites[j].site_id: unique_pop[j] for j in ordered},
        site_unique_high_need={sites[j].site_id: unique_hn[j] for j in ordered},
        nearest_selected=nearest_selected_site(demand, sites, selected),
    )


def solve_population_first(
    k: int,
    miles: float,
    sites: list[CandidateSite],
    demand: list[DemandPoint],
) -> tuple[list[int], str]:
    """Need-blind solution: every tract weighted equally, so the optimizer
    simply reaches as many residents as it can. Used only as a comparison."""
    site_pos = {s.site_id: j for j, s in enumerate(sites)}
    flat = [
        DemandPoint(d.tract_geoid_2020, d.lat, d.lon, d.population, 1.0, d.block_group_geoid)
        for d in demand
    ]
    result = run_maximal_covering_location(
        sites,
        flat,
        k_sites=k,
        distance_threshold_miles=miles,
        time_limit_seconds=SOLVER_TIME_LIMIT_SECONDS,
        deterministic=True,
    )
    return sorted(site_pos[s] for s in result.selected_sites), result.status
