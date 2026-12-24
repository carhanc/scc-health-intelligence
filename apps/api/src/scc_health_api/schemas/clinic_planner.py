"""Response schemas for the mobile-clinic planner (/api/v1/clinic-planner/*).

Everything here is a precomputed, modeled planning scenario (DEC-093):
which transit stops, if used for mobile clinics, would put the most
high-need residents within reach. None of these fields is a forecast of
visits, savings, or health outcomes.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

DataMode = Literal["live", "demo"]


class PlannerLens(BaseModel):
    lens_id: str
    label: str
    description: str
    kind: Literal["domain", "scenario"]
    n_tracts_scored: int
    n_tracts_total: int


class PlannerProvenance(BaseModel):
    """What the planner was built from, so every number on the page can
    state its source, method, geography, and limits."""

    planner_version: str
    built_at: str
    distance_method: str
    candidate_source: str
    candidate_count: int
    high_need_definition: str
    population_source: str
    random_draws: int
    random_seed: int
    source_ids: list[str]
    geography: str
    unit: str
    method: str
    quality_note: str


class PlannerOptionsResponse(BaseModel):
    data_mode: DataMode
    lenses: list[PlannerLens]
    site_counts: list[int]
    distances_miles: list[float]
    default_lens: str
    default_sites: int
    default_miles: float
    provenance: PlannerProvenance


class PlannerSite(BaseModel):
    visit_order: int
    site_id: str
    name: str
    lat: float
    lon: float
    weekday_trips: int
    unique_population_reached: float
    unique_high_need_population_reached: float
    nearest_place: str | None


class PlannerComparison(BaseModel):
    """The same reach measured for simple alternatives, on the same
    high-need definition, so the optimizer's result can be judged."""

    random_mean_high_need_reached: float
    random_p90_high_need_reached: float
    share_of_random_draws_beaten: float
    busiest_stops_high_need_reached: float
    population_first_high_need_reached: float
    population_first_population_reached: float


class PlannerTract(BaseModel):
    tract_geoid_2020: str
    name: str
    place: str | None
    population: float | None
    need_score: float | None
    need_rank: int | None
    is_high_need: bool
    within_reach: bool
    nearest_site_id: str | None
    nearest_site_name: str | None
    nearest_site_miles: float | None


class PlannerPlanResponse(BaseModel):
    data_mode: DataMode
    run_id: str
    lens: PlannerLens
    k_sites: int
    distance_miles: float
    status: str
    population_reached: float
    total_population: float
    high_need_population_reached: float
    total_high_need_population: float
    high_need_tracts_reached: int
    high_need_tracts_total: int
    sites: list[PlannerSite]
    comparison: PlannerComparison
    tracts: list[PlannerTract]
    assumptions: list[str]
    provenance: PlannerProvenance
