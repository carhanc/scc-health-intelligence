"""Write the clinic planner's answers to static files the website can serve.

The website asks the data service first and uses these files only when that
service does not have the planner yet (DEC-094). Every value is taken from the
API's own responses, so the two can't drift apart in shape or method.

    uv run python scripts/export_clinic_planner_snapshot.py \
        --warehouse <warehouse with planner tables> --release <data build id>
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

OUT_DIR = Path(__file__).resolve().parents[1] / "apps" / "web" / "public" / "clinic-planner"
VARYING_TRACT_FIELDS = ("within_reach", "nearest_site_id", "nearest_site_miles")


def plan_key(sites: int, miles: float) -> str:
    return f"{sites}_{miles:g}"


def pack(plans: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Store what every plan of a lens shares once, and only the rest per plan."""
    first = next(iter(plans.values()))
    common = {
        field: value
        for field, value in first.items()
        if field != "tracts" and all(p[field] == value for p in plans.values())
    }
    tracts = [
        {k: v for k, v in t.items() if k not in VARYING_TRACT_FIELDS and k != "nearest_site_name"}
        for t in first["tracts"]
    ]
    packed = {
        key: {
            **{f: v for f, v in plan.items() if f != "tracts" and f not in common},
            "reach": [[t[f] for f in VARYING_TRACT_FIELDS] for t in plan["tracts"]],
        }
        for key, plan in plans.items()
    }
    return {"common": common, "tracts": tracts, "plans": packed}


def unpack(snapshot: dict[str, Any], key: str) -> dict[str, Any]:
    """Mirror of `unpackPlan` in apps/web/lib/planner-snapshot.ts."""
    plan = {**snapshot["common"], **snapshot["plans"][key]}
    reach = plan.pop("reach")
    names = {s["site_id"]: s["name"] for s in plan["sites"]}
    plan["tracts"] = [
        {
            **tract,
            **dict(zip(VARYING_TRACT_FIELDS, row, strict=True)),
            "nearest_site_name": names.get(row[1]),
        }
        for tract, row in zip(snapshot["tracts"], reach, strict=True)
    ]
    return plan


def write(path: Path, payload: dict[str, Any]) -> int:
    text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")
    return len(text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warehouse", required=True, type=Path)
    parser.add_argument("--release", required=True, help="data build id the warehouse came from")
    args = parser.parse_args()
    os.environ["SCC_HEALTH_WAREHOUSE_PATH"] = str(args.warehouse.resolve())

    # Imported after the warehouse path is set, which the app reads at startup.
    from fastapi.testclient import TestClient
    from scc_health_api.main import app

    client = TestClient(app, base_url="http://localhost")

    def get(path: str, **params: Any) -> dict[str, Any]:
        response = client.get(f"/api/v1/clinic-planner/{path}", params=params)
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    options = get("options")
    total = write(OUT_DIR / "options.json", {**options, "snapshot_release": args.release})
    for lens in options["lenses"]:
        plans = {
            plan_key(k, m): get("plan", lens=lens["lens_id"], sites=k, miles=m)
            for k in options["site_counts"]
            for m in options["distances_miles"]
        }
        snapshot = pack(plans)
        for key, plan in plans.items():
            if unpack(snapshot, key) != plan:
                raise SystemExit(f"Snapshot does not reproduce {lens['lens_id']} {key}")
        total += write(OUT_DIR / f"{lens['lens_id']}.json", snapshot)
    print(f"Wrote {len(options['lenses'])} lenses to {OUT_DIR} ({total / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
