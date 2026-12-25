"""Audit suite for the precomputed clinic planner grid (DEC-093).

Checks the tables written by `run_clinic_planner_pipeline.py` for the
failure modes that would make the planner misleading: a missing or
partial grid, impossible coverage numbers, a result that gets worse as
more sites are allowed, a per-tract reach flag that disagrees with the
stored distance, a lost leading zero in a tract ID, or a planner that
quietly disagrees with the existing Access Lab scenario it extends.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from scc_health_pipeline.audits.geography_audits import AuditReport, _fetchone

_TABLES = [
    "clinic_planner_config",
    "clinic_planner_lenses",
    "clinic_planner_lens_tracts",
    "clinic_planner_candidates",
    "clinic_planner_runs",
    "clinic_planner_sites",
    "clinic_planner_tract_status",
]
TRACT_GEOID_LENGTH = 11


def _exists(conn: duckdb.DuckDBPyConnection, table: str) -> bool:
    row = conn.execute(
        "SELECT COUNT(*) FROM information_schema.tables "
        "WHERE table_schema = 'analytics' AND table_name = ?",
        [table],
    ).fetchone()
    return bool(row and row[0] > 0)


def run_clinic_planner_audits(warehouse_path: Path) -> AuditReport:
    report = AuditReport()
    if not warehouse_path.exists():
        report.add(
            "clinic_planner_warehouse_exists",
            False,
            f"Warehouse file {warehouse_path} does not exist. Run `make data` first.",
        )
        return report

    conn = duckdb.connect(str(warehouse_path), read_only=True)
    try:
        for table in _TABLES:
            ok = _exists(conn, table)
            report.add(
                f"clinic_planner_table_exists_{table}",
                ok,
                f"analytics.{table} "
                f"{'exists' if ok else 'is MISSING -- run run_clinic_planner_pipeline.'}",
            )
        if not all(_exists(conn, t) for t in _TABLES):
            return report
        _grid_complete(conn, report)
        _numbers_are_possible(conn, report)
        _more_sites_never_worse(conn, report)
        _sites_match_runs(conn, report)
        _tract_status_consistent(conn, report)
        _agrees_with_existing_scenario(conn, report)
    finally:
        conn.close()
    return report


def _grid_complete(conn: duckdb.DuckDBPyConnection, report: AuditReport) -> None:
    (n_runs, n_unique, n_lenses, n_k, n_mi) = _fetchone(
        conn,
        "SELECT COUNT(*), COUNT(DISTINCT run_id), COUNT(DISTINCT lens_id), "
        "COUNT(DISTINCT k_sites), COUNT(DISTINCT distance_miles) "
        "FROM analytics.clinic_planner_runs",
    )
    report.add(
        "clinic_planner_grid_complete",
        n_runs == n_unique == n_lenses * n_k * n_mi and n_runs > 0,
        f"{n_runs} runs = {n_lenses} lenses x {n_k} site counts x {n_mi} distances, "
        f"{n_unique} unique run ids.",
    )
    (bad_status,) = _fetchone(
        conn,
        "SELECT COUNT(*) FROM analytics.clinic_planner_runs "
        "WHERE status NOT IN ('OPTIMAL', 'FEASIBLE')",
    )
    report.add(
        "clinic_planner_every_cell_solved",
        bad_status == 0,
        f"{bad_status} grid cells have no solution (no equity constraint is applied, so every "
        "cell should be solvable).",
    )
    (n_lens_tract,) = _fetchone(
        conn, "SELECT COUNT(*) FROM analytics.clinic_planner_lens_tracts WHERE need_score IS NULL"
    )
    report.add(
        "clinic_planner_lens_scores_present",
        n_lens_tract == 0,
        f"{n_lens_tract} tract/lens pairs have no need score "
        "(they would silently count as zero need).",
    )


def _numbers_are_possible(conn: duckdb.DuckDBPyConnection, report: AuditReport) -> None:
    (bad,) = _fetchone(
        conn,
        """
        SELECT COUNT(*) FROM analytics.clinic_planner_runs
        WHERE population_reached < 0 OR population_reached > total_population
           OR high_need_population_reached < 0
           OR high_need_population_reached > total_high_need_population
           OR high_need_population_reached > population_reached
           OR share_of_random_draws_beaten < 0 OR share_of_random_draws_beaten > 1
           OR high_need_tracts_reached > high_need_tracts_total
        """,
    )
    report.add(
        "clinic_planner_coverage_numbers_possible",
        bad == 0,
        f"{bad} runs report coverage outside 0..total, high-need above total reach, or an "
        "impossible share.",
    )
    (nulls,) = _fetchone(
        conn,
        "SELECT COUNT(*) FROM analytics.clinic_planner_runs WHERE population_reached IS NULL "
        "OR high_need_population_reached IS NULL OR random_mean_high_need_reached IS NULL",
    )
    report.add(
        "clinic_planner_no_null_results",
        nulls == 0,
        f"{nulls} runs have null reach or comparison values.",
    )


def _more_sites_never_worse(conn: duckdb.DuckDBPyConnection, report: AuditReport) -> None:
    (bad,) = _fetchone(
        conn,
        """
        SELECT COUNT(*) FROM analytics.clinic_planner_runs a
        JOIN analytics.clinic_planner_runs b
          ON a.lens_id = b.lens_id AND a.distance_miles = b.distance_miles
         AND b.k_sites > a.k_sites
        WHERE b.objective_value < a.objective_value - 1e-6
        """,
    )
    report.add(
        "clinic_planner_more_sites_never_worse",
        bad == 0,
        f"{bad} pairs where allowing more sites produced a lower objective (impossible for a "
        "maximizing model).",
    )


def _sites_match_runs(conn: duckdb.DuckDBPyConnection, report: AuditReport) -> None:
    (bad,) = _fetchone(
        conn,
        """
        SELECT COUNT(*) FROM (
            SELECT r.run_id, r.k_sites, COUNT(s.site_id) AS n
            FROM analytics.clinic_planner_runs r
            LEFT JOIN analytics.clinic_planner_sites s USING (run_id)
            GROUP BY r.run_id, r.k_sites
            HAVING COUNT(s.site_id) < 1 OR COUNT(s.site_id) > r.k_sites
        )
        """,
    )
    report.add(
        "clinic_planner_site_counts_within_limit",
        bad == 0,
        f"{bad} runs list zero sites or more sites than allowed.",
    )
    (orphans,) = _fetchone(
        conn,
        "SELECT COUNT(*) FROM analytics.clinic_planner_sites s "
        "LEFT JOIN analytics.clinic_planner_candidates c USING (site_id) WHERE c.site_id IS NULL",
    )
    report.add(
        "clinic_planner_sites_are_known_candidates",
        orphans == 0,
        f"{orphans} selected sites are not in the candidate list.",
    )


def _tract_status_consistent(conn: duckdb.DuckDBPyConnection, report: AuditReport) -> None:
    (min_len, max_len, bad_prefix) = _fetchone(
        conn,
        "SELECT MIN(LENGTH(tract_geoid_2020)), MAX(LENGTH(tract_geoid_2020)), "
        "SUM(CASE WHEN tract_geoid_2020 NOT LIKE '06085%' THEN 1 ELSE 0 END) "
        "FROM analytics.clinic_planner_tract_status",
    )
    report.add(
        "clinic_planner_tract_ids_preserved",
        min_len == TRACT_GEOID_LENGTH and max_len == TRACT_GEOID_LENGTH and not bad_prefix,
        f"Tract ID lengths {min_len}-{max_len}; {bad_prefix or 0} IDs outside Santa Clara County "
        "(leading zeros must be preserved).",
    )
    (bad,) = _fetchone(
        conn,
        """
        SELECT COUNT(*) FROM analytics.clinic_planner_tract_status t
        JOIN analytics.clinic_planner_runs r USING (run_id)
        WHERE t.within_reach <> (t.nearest_site_miles <= r.distance_miles)
        """,
    )
    report.add(
        "clinic_planner_reach_flag_matches_distance",
        bad == 0,
        f"{bad} tract rows whose within-reach flag disagrees with the stored distance to the "
        "nearest chosen stop.",
    )
    (short,) = _fetchone(
        conn,
        """
        SELECT COUNT(*) FROM (
            SELECT run_id, COUNT(*) AS n FROM analytics.clinic_planner_tract_status GROUP BY run_id
        ) WHERE n <> (SELECT COUNT(DISTINCT tract_geoid_2020)
                      FROM analytics.clinic_planner_lens_tracts)
        """,
    )
    report.add(
        "clinic_planner_every_run_covers_every_tract",
        short == 0,
        f"{short} runs do not list every tract.",
    )
    (pop_mismatch,) = _fetchone(
        conn,
        """
        SELECT COUNT(*) FROM analytics.clinic_planner_runs r
        WHERE r.high_need_tracts_reached <> (
            SELECT COUNT(*) FROM analytics.clinic_planner_tract_status t
            JOIN analytics.clinic_planner_lens_tracts l
              ON l.lens_id = r.lens_id AND l.tract_geoid_2020 = t.tract_geoid_2020
            WHERE t.run_id = r.run_id AND t.within_reach AND l.is_high_need)
        """,
    )
    report.add(
        "clinic_planner_high_need_counts_match_tract_rows",
        pop_mismatch == 0,
        f"{pop_mismatch} runs whose high-need tracts-reached count disagrees with the tract rows.",
    )


def _agrees_with_existing_scenario(conn: duckdb.DuckDBPyConnection, report: AuditReport) -> None:
    if not _exists(conn, "optimization_runs"):
        report.add(
            "clinic_planner_matches_existing_scenario", True, "No stored scenarios to compare."
        )
        return
    row = conn.execute(
        """
        SELECT o.high_need_population_covered, o.population_covered, r.high_need_population_reached,
               r.population_reached
        FROM analytics.optimization_runs o, analytics.clinic_planner_runs r
        WHERE o.run_id = 'mobile_clinic_no_equity_constraint'
          AND r.lens_id = 'health_burden' AND r.k_sites = o.k_sites
          AND r.distance_miles = o.distance_threshold_miles
        """
    ).fetchone()
    if row is None:
        report.add(
            "clinic_planner_matches_existing_scenario", True, "Comparable scenario not in grid."
        )
        return
    ok = abs(row[0] - row[2]) < 1.0 and abs(row[1] - row[3]) < 1.0
    report.add(
        "clinic_planner_matches_existing_scenario",
        ok,
        f"Grid cell (health burden, same sites and distance) reaches {row[3]:,.0f} people / "
        f"{row[2]:,.0f} high-need; the stored Access Lab scenario says "
        f"{row[1]:,.0f} / {row[0]:,.0f}.",
    )
