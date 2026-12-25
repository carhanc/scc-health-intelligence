"""The clinic planner audit suite must pass on consistent tables and fail,
by name, on each kind of inconsistency it exists to catch."""

from __future__ import annotations

from pathlib import Path

import duckdb
from scc_health_pipeline.audits.clinic_planner_audits import run_clinic_planner_audits

T1, T2 = "06085500100", "06085500200"
RUN = "health_burden__k1__mi2"


def _warehouse(path: Path) -> None:
    c = duckdb.connect(str(path))
    c.execute("CREATE SCHEMA analytics")
    c.execute("CREATE TABLE analytics.clinic_planner_config (key VARCHAR, value VARCHAR)")
    c.execute(
        "CREATE TABLE analytics.clinic_planner_lenses (lens_id VARCHAR, label VARCHAR, "
        "description VARCHAR, kind VARCHAR, n_tracts_scored BIGINT, n_tracts_total BIGINT)"
    )
    c.execute(
        "CREATE TABLE analytics.clinic_planner_lens_tracts (lens_id VARCHAR, "
        "tract_geoid_2020 VARCHAR, need_score DOUBLE, need_rank BIGINT, is_high_need BOOLEAN)"
    )
    c.execute(
        f"INSERT INTO analytics.clinic_planner_lens_tracts VALUES "
        f"('health_burden','{T1}',90,1,true),('health_burden','{T2}',40,2,false)"
    )
    c.execute(
        "CREATE TABLE analytics.clinic_planner_candidates (site_id VARCHAR, site_name VARCHAR, "
        "lat DOUBLE, lon DOUBLE, weekday_trips_serving_stop BIGINT, site_type VARCHAR)"
    )
    c.execute(
        "INSERT INTO analytics.clinic_planner_candidates VALUES ('s1','Main',37.3,-121.9,9,'t')"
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
        f"INSERT INTO analytics.clinic_planner_runs VALUES ('{RUN}','health_burden',1,2.0,"
        "'OPTIMAL',10.0,300,100,300,100,1,1,50,80,0.9,60,0,200,'s1')"
    )
    c.execute(
        "CREATE TABLE analytics.clinic_planner_sites (run_id VARCHAR, site_id VARCHAR, "
        "visit_order BIGINT, unique_population_reached DOUBLE, "
        "unique_high_need_population_reached DOUBLE)"
    )
    c.execute(f"INSERT INTO analytics.clinic_planner_sites VALUES ('{RUN}','s1',1,300,100)")
    c.execute(
        "CREATE TABLE analytics.clinic_planner_tract_status (run_id VARCHAR, "
        "tract_geoid_2020 VARCHAR, within_reach BOOLEAN, nearest_site_id VARCHAR, "
        "nearest_site_miles DOUBLE)"
    )
    c.execute(
        f"INSERT INTO analytics.clinic_planner_tract_status VALUES "
        f"('{RUN}','{T1}',true,'s1',0.5),('{RUN}','{T2}',true,'s1',1.5)"
    )
    c.close()


def _failed(path: Path) -> set[str]:
    report = run_clinic_planner_audits(path)
    return {f.check for f in report.findings if not f.passed}


def test_consistent_tables_pass(tmp_path: Path) -> None:
    path = tmp_path / "w.duckdb"
    _warehouse(path)
    assert _failed(path) == set()


def test_a_reach_flag_that_disagrees_with_distance_is_caught(tmp_path: Path) -> None:
    path = tmp_path / "w.duckdb"
    _warehouse(path)
    c = duckdb.connect(str(path))
    c.execute(
        "UPDATE analytics.clinic_planner_tract_status SET within_reach = false "
        f"WHERE tract_geoid_2020 = '{T2}'"
    )
    c.close()
    assert "clinic_planner_reach_flag_matches_distance" in _failed(path)


def test_more_people_reached_than_exist_is_caught(tmp_path: Path) -> None:
    path = tmp_path / "w.duckdb"
    _warehouse(path)
    c = duckdb.connect(str(path))
    c.execute("UPDATE analytics.clinic_planner_runs SET population_reached = 999")
    c.close()
    assert "clinic_planner_coverage_numbers_possible" in _failed(path)


def test_a_lost_leading_zero_in_a_tract_id_is_caught(tmp_path: Path) -> None:
    path = tmp_path / "w.duckdb"
    _warehouse(path)
    c = duckdb.connect(str(path))
    c.execute(
        "UPDATE analytics.clinic_planner_tract_status SET tract_geoid_2020 = '6085500100' "
        f"WHERE tract_geoid_2020 = '{T1}'"
    )
    c.close()
    assert "clinic_planner_tract_ids_preserved" in _failed(path)


def test_more_stops_listed_than_allowed_is_caught(tmp_path: Path) -> None:
    path = tmp_path / "w.duckdb"
    _warehouse(path)
    c = duckdb.connect(str(path))
    c.execute(f"INSERT INTO analytics.clinic_planner_sites VALUES ('{RUN}','s1',2,0,0)")
    c.close()
    assert "clinic_planner_site_counts_within_limit" in _failed(path)


def test_a_missing_table_is_reported_not_crashed(tmp_path: Path) -> None:
    path = tmp_path / "w.duckdb"
    c = duckdb.connect(str(path))
    c.execute("CREATE SCHEMA analytics")
    c.close()
    assert "clinic_planner_table_exists_clinic_planner_runs" in _failed(path)
