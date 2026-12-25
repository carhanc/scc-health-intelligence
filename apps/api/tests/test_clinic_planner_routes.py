"""Tests for /api/v1/clinic-planner/*, run against a tiny warehouse built
in a temp directory, so they need neither the full local warehouse nor the
pipeline package (DEC-022 boundary)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient
from scc_health_api.main import app
from scc_health_api.settings import Settings, get_settings

T1, T2, T3 = "06085500100", "06085500200", "06085500300"


def _build(path: Path, with_planner: bool = True) -> None:
    c = duckdb.connect(str(path))
    for schema in ("geo", "social", "analytics"):
        c.execute(f"CREATE SCHEMA {schema}")
    c.execute("CREATE TABLE geo.tracts (tract_geoid_2020 VARCHAR, name_long VARCHAR)")
    c.execute(
        f"INSERT INTO geo.tracts VALUES ('{T1}','Census Tract 5001'),"
        f"('{T2}','Census Tract 5002'),('{T3}','Census Tract 5003')"
    )
    c.execute("CREATE TABLE geo.places (place_geoid VARCHAR, name VARCHAR)")
    c.execute("INSERT INTO geo.places VALUES ('0668000','San Jose')")
    c.execute(
        "CREATE TABLE geo.tract_place_assignment (tract_geoid_2020 VARCHAR, place_geoid VARCHAR)"
    )
    c.execute(
        f"INSERT INTO geo.tract_place_assignment VALUES ('{T1}','0668000'),"
        f"('{T2}','0668000'),('{T3}','0668000')"
    )
    c.execute(
        "CREATE TABLE social.acs_observations "
        "(tract_geoid_2020 VARCHAR, variable_id VARCHAR, estimate DOUBLE)"
    )
    c.execute(
        f"INSERT INTO social.acs_observations VALUES ('{T1}','B01003_E001',1000),"
        f"('{T2}','B01003_E001',2000),('{T3}','B01003_E001',3000)"
    )
    if with_planner:
        _build_planner_tables(c)
    c.close()


def _build_planner_tables(c: duckdb.DuckDBPyConnection) -> None:
    c.execute("CREATE TABLE analytics.clinic_planner_config (key VARCHAR, value VARCHAR)")
    config = {
        "planner_version": "clinic_planner_v1",
        "built_at": "2026-01-01T00:00:00+00:00",
        "distance_method": "straight_line_screening",
        "candidate_source": "VTA GTFS transit stops",
        "candidate_count": "2",
        "high_need_definition": "top quartile of the chosen lens's score",
        "random_draws": "1000",
        "random_seed": "1",
        "k_sites_grid": "1,2",
        "distance_miles_grid": "1,2",
        "population_source": "ACS B01003",
    }
    for k, v in config.items():
        c.execute("INSERT INTO analytics.clinic_planner_config VALUES (?, ?)", [k, v])
    c.execute(
        "CREATE TABLE analytics.clinic_planner_lenses (lens_id VARCHAR, label VARCHAR, "
        "description VARCHAR, kind VARCHAR, n_tracts_scored BIGINT, n_tracts_total BIGINT)"
    )
    c.execute(
        "INSERT INTO analytics.clinic_planner_lenses "
        "VALUES ('health_burden','Overall health burden','d','domain',3,3)"
    )
    c.execute(
        "CREATE TABLE analytics.clinic_planner_lens_tracts (lens_id VARCHAR, "
        "tract_geoid_2020 VARCHAR, need_score DOUBLE, need_rank BIGINT, is_high_need BOOLEAN)"
    )
    c.execute(
        f"INSERT INTO analytics.clinic_planner_lens_tracts VALUES "
        f"('health_burden','{T1}',90,1,true),('health_burden','{T2}',50,3,false),"
        f"('health_burden','{T3}',70,2,false)"
    )
    c.execute(
        "CREATE TABLE analytics.clinic_planner_candidates (site_id VARCHAR, site_name VARCHAR, "
        "lat DOUBLE, lon DOUBLE, weekday_trips_serving_stop BIGINT, site_type VARCHAR)"
    )
    c.execute(
        "INSERT INTO analytics.clinic_planner_candidates VALUES "
        "('s1','Main & 1st',37.3,-121.9,800,'transit_hub'),"
        "('s2','Oak & 2nd',37.4,-121.8,700,'transit_hub')"
    )
    c.execute(
        "CREATE TABLE analytics.clinic_planner_runs (run_id VARCHAR, lens_id VARCHAR, "
        "k_sites BIGINT, distance_miles DOUBLE, status VARCHAR, objective_value DOUBLE, "
        "total_population DOUBLE, total_high_need_population DOUBLE, population_reached DOUBLE, "
        "high_need_population_reached DOUBLE, high_need_tracts_total BIGINT, "
        "high_need_tracts_reached BIGINT, random_mean_high_need_reached DOUBLE, "
        "random_p90_high_need_reached DOUBLE, share_of_random_draws_beaten DOUBLE, "
        "busiest_stops_high_need_reached DOUBLE, population_first_high_need_reached DOUBLE, "
        "population_first_population_reached DOUBLE, selected_site_ids VARCHAR)"
    )
    c.execute(
        "INSERT INTO analytics.clinic_planner_runs VALUES "
        "('health_burden__k1__mi2','health_burden',1,2.0,'OPTIMAL',100.0,"
        "6000,1000,4000,1000,1,1,500,800,0.9,600,0,2000,'s1')"
    )
    c.execute(
        "CREATE TABLE analytics.clinic_planner_sites (run_id VARCHAR, site_id VARCHAR, "
        "visit_order BIGINT, unique_population_reached DOUBLE, "
        "unique_high_need_population_reached DOUBLE)"
    )
    c.execute(
        "INSERT INTO analytics.clinic_planner_sites "
        "VALUES ('health_burden__k1__mi2','s1',1,4000,1000)"
    )
    c.execute(
        "CREATE TABLE analytics.clinic_planner_tract_status (run_id VARCHAR, "
        "tract_geoid_2020 VARCHAR, within_reach BOOLEAN, nearest_site_id VARCHAR, "
        "nearest_site_miles DOUBLE)"
    )
    c.execute(
        f"INSERT INTO analytics.clinic_planner_tract_status VALUES "
        f"('health_burden__k1__mi2','{T1}',true,'s1',0.4),"
        f"('health_burden__k1__mi2','{T2}',false,'s1',5.0),"
        f"('health_burden__k1__mi2','{T3}',true,'s1',1.9)"
    )


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    path = tmp_path / "warehouse.duckdb"
    _build(path)
    app.dependency_overrides[get_settings] = lambda: Settings(
        scc_health_warehouse_path=path, scc_health_demo_warehouse_path=tmp_path / "none.duckdb"
    )
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def client_without_planner(tmp_path: Path) -> Iterator[TestClient]:
    path = tmp_path / "old_release.duckdb"
    _build(path, with_planner=False)
    app.dependency_overrides[get_settings] = lambda: Settings(
        scc_health_warehouse_path=path, scc_health_demo_warehouse_path=tmp_path / "none.duckdb"
    )
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_options_list_the_choices_and_provenance(client: TestClient) -> None:
    body = client.get("/api/v1/clinic-planner/options").json()
    assert body["site_counts"] == [1, 2]
    assert body["distances_miles"] == [1.0, 2.0]
    assert body["lenses"][0]["lens_id"] == "health_burden"
    prov = body["provenance"]
    assert prov["distance_method"] == "straight_line_screening"
    assert prov["source_ids"] == ["vta_gtfs", "acs_5year_b01003"]
    assert "not a forecast" in prov["quality_note"].lower()


def test_plan_returns_sites_comparison_and_ranked_tracts(client: TestClient) -> None:
    r = client.get("/api/v1/clinic-planner/plan?lens=health_burden&sites=1&miles=2")
    assert r.status_code == 200
    body = r.json()
    assert body["population_reached"] == 4000
    assert body["high_need_population_reached"] == 1000
    assert [s["site_id"] for s in body["sites"]] == ["s1"]
    assert body["sites"][0]["name"] == "Main & 1st"
    assert body["sites"][0]["nearest_place"] == "San Jose"
    assert body["comparison"]["share_of_random_draws_beaten"] == 0.9
    # ranked by need, highest first, with reach and leading zeros kept
    assert [t["tract_geoid_2020"] for t in body["tracts"]] == [T1, T3, T2]
    assert body["tracts"][0]["within_reach"] is True
    assert body["tracts"][2]["within_reach"] is False
    assert body["tracts"][2]["nearest_site_miles"] == 5.0
    assert body["tracts"][0]["population"] == 1000


def test_plan_wording_never_claims_outcomes(client: TestClient) -> None:
    body = client.get("/api/v1/clinic-planner/plan?lens=health_burden&sites=1&miles=2").json()
    text = " ".join(body["assumptions"]).lower() + body["provenance"]["quality_note"].lower()
    assert "not a decided plan" in text and "forecast" in text
    for banned in ("people served", "lives saved", "improved health outcomes", "will reduce"):
        assert banned not in text


@pytest.mark.parametrize(
    "query,fragment",
    [
        ("lens=nope&sites=1&miles=2", "Unknown priority lens"),
        ("lens=health_burden&sites=7&miles=2", "not precomputed"),
        ("lens=health_burden&sites=1&miles=1.5", "not precomputed"),
    ],
)
def test_values_outside_the_grid_are_a_clear_422(
    client: TestClient, query: str, fragment: str
) -> None:
    r = client.get(f"/api/v1/clinic-planner/plan?{query}")
    assert r.status_code == 422
    assert fragment in r.json()["detail"]


def test_a_grid_value_with_no_stored_run_is_a_404_not_a_guess(client: TestClient) -> None:
    # k=2 is in the advertised grid but this tiny warehouse only stored k=1.
    assert (
        client.get("/api/v1/clinic-planner/plan?lens=health_burden&sites=2&miles=2").status_code
        == 404
    )


def test_old_data_release_shows_unavailable_not_an_error(
    client_without_planner: TestClient,
) -> None:
    for path in ("options", "plan?lens=health_burden&sites=1&miles=2"):
        r = client_without_planner.get(f"/api/v1/clinic-planner/{path}")
        assert r.status_code == 503
        assert "next published data release" in r.json()["detail"]
