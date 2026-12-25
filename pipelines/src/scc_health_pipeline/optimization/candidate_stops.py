"""Candidate mobile-clinic sites: the busiest VTA GTFS transit stops.

"The 50 busiest stops" is ambiguous when several stops tie on weekday
trips at the cutoff. A plain `ORDER BY trips DESC LIMIT 50` keeps an
arbitrary subset of the tied stops, and in the 2026-10 data that choice
alone moved the headline scenario (5 sites, 2 miles) between 246,024 and
238,240 high-need residents reached. The rule here removes the
arbitrariness: take every stop whose trip count is at least that of the
Nth-busiest stop, so all tied stops are in or all are out. Order is
busiest first, then stop id, so the result is identical on every run.
"""

from __future__ import annotations

import duckdb

DEFAULT_CANDIDATE_COUNT = 50


def fetch_candidate_stop_rows(
    conn: duckdb.DuckDBPyConnection, count: int = DEFAULT_CANDIDATE_COUNT
) -> list[tuple[str, str, float, float, int]]:
    """(stop_id, stop_name, lat, lon, weekday_trips) for the `count`
    busiest stops plus any stops tied with the last one."""
    return [
        (str(sid), str(name), float(lat), float(lon), int(trips))
        for sid, name, lat, lon, trips in conn.execute(
            """
            SELECT stop_id, stop_name, stop_lat, stop_lon, distinct_trips_serving_stop
            FROM resources.transit_stop_frequency_summary
            WHERE distinct_trips_serving_stop >= (
                SELECT distinct_trips_serving_stop
                FROM resources.transit_stop_frequency_summary
                ORDER BY distinct_trips_serving_stop DESC, stop_id
                OFFSET ? LIMIT 1
            )
            ORDER BY distinct_trips_serving_stop DESC, stop_id
            """,
            [count - 1],
        ).fetchall()
    ]
