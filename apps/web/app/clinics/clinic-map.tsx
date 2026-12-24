"use client";

import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import { useQuery } from "@tanstack/react-query";
import { api, type PlannerPlanResponse } from "@/lib/api";
import { BASE_GEOMETRY_SCENARIO } from "../map-home/constants";

if (typeof window !== "undefined") maplibregl.setWorkerUrl("/maplibre/maplibre-gl-worker.mjs");

const BASEMAP_STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
const BASEMAP_FIRST_LABEL_LAYER = "waterway_line_label";
const SOURCE = "clinic-tracts";

type Status = "reached_high" | "reached_other" | "left_out" | "other";

export const STATUS_STYLE: Record<Status, { color: string; label: string }> = {
  reached_high: { color: "#0f6b63", label: "Highest-need neighborhood within reach" },
  reached_other: { color: "#a6d8d2", label: "Other neighborhood within reach" },
  left_out: { color: "#f2d3b0", label: "Highest-need neighborhood still out of reach" },
  other: { color: "#eceeed", label: "Other neighborhood, out of reach" },
};

function statusFor(t: { is_high_need: boolean; within_reach: boolean }): Status {
  if (t.within_reach) return t.is_high_need ? "reached_high" : "reached_other";
  return t.is_high_need ? "left_out" : "other";
}

function createHatch(): ImageData {
  const size = 10;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d")!;
  ctx.clearRect(0, 0, size, size);
  ctx.strokeStyle = "#a4530f";
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.moveTo(0, size);
  ctx.lineTo(size, 0);
  ctx.moveTo(-size / 2, size / 2);
  ctx.lineTo(size / 2, -size / 2);
  ctx.moveTo(size / 2, size * 1.5);
  ctx.lineTo(size * 1.5, size / 2);
  ctx.stroke();
  return ctx.getImageData(0, 0, size, size);
}

/** County map for a precomputed clinic plan: neighborhoods shaded by
 * whether they are within reach, with numbered markers at the chosen
 * stops. Meaning is carried by color, a hatch pattern, and the legend and
 * ranked list beside it, never by color alone. */
export function ClinicMap({ plan }: { plan: PlannerPlanResponse }) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const [ready, setReady] = useState(false);
  const [layersAdded, setLayersAdded] = useState(false);

  const boundaries = useQuery({
    queryKey: ["tract-boundaries", BASE_GEOMETRY_SCENARIO],
    queryFn: () => api.getAllTractBoundaries(BASE_GEOMETRY_SCENARIO),
    retry: 1,
    staleTime: 5 * 60 * 1000,
  });

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: BASEMAP_STYLE_URL,
      bounds: [
        [-122.2, 36.88],
        [-121.2, 37.5],
      ],
      fitBoundsOptions: { padding: 12 },
      attributionControl: false,
      dragRotate: false,
      pitchWithRotate: false,
    });
    map.touchZoomRotate.disableRotation();
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
    const markReady = () => setReady(true);
    map.once("load", markReady);
    map.once("idle", markReady);
    if (map.isStyleLoaded()) markReady();
    mapRef.current = map;
    return () => {
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
      setLayersAdded(false);
    };
  }, []);

  /* Add the tract layers once geometry and style are ready. */
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || !boundaries.data || map.getSource(SOURCE)) return;
    map.addSource(SOURCE, {
      type: "geojson",
      data: boundaries.data as unknown as GeoJSON.FeatureCollection,
      promoteId: "tract_geoid_2020",
    });
    const before = map.getLayer(BASEMAP_FIRST_LABEL_LAYER) ? BASEMAP_FIRST_LABEL_LAYER : undefined;
    /* eslint-disable @typescript-eslint/no-explicit-any */
    const state: any = ["coalesce", ["feature-state", "status"], "other"];
    map.addLayer(
      {
        id: "clinic-fill",
        type: "fill",
        source: SOURCE,
        paint: {
          "fill-color": [
            "match",
            state,
            "reached_high", STATUS_STYLE.reached_high.color,
            "reached_other", STATUS_STYLE.reached_other.color,
            "left_out", STATUS_STYLE.left_out.color,
            STATUS_STYLE.other.color,
          ] as any,
          "fill-opacity": 0.92,
        },
      },
      before,
    );
    if (!map.hasImage("clinic-hatch")) map.addImage("clinic-hatch", createHatch());
    map.addLayer(
      {
        id: "clinic-hatch",
        type: "fill",
        source: SOURCE,
        paint: {
          "fill-pattern": "clinic-hatch",
          "fill-opacity": ["case", ["==", state, "left_out"], 0.95, 0] as any,
        },
      },
      before,
    );
    map.addLayer(
      {
        id: "clinic-outline",
        type: "line",
        source: SOURCE,
        paint: { "line-color": "#ffffff", "line-opacity": 0.9, "line-width": 0.5 },
      },
      before,
    );
    /* eslint-enable @typescript-eslint/no-explicit-any */
    const bounds = new maplibregl.LngLatBounds();
    for (const f of boundaries.data.features) {
      const g = f.geometry as GeoJSON.Geometry;
      const rings = g.type === "Polygon" ? g.coordinates.flat() : g.type === "MultiPolygon" ? g.coordinates.flat(2) : [];
      for (const [lng, lat] of rings as [number, number][]) bounds.extend([lng, lat]);
    }
    if (!bounds.isEmpty()) map.fitBounds(bounds, { padding: 14, animate: false });
    setLayersAdded(true);
  }, [ready, boundaries.data]);

  /* Paint the plan: per-tract status via feature state, numbered markers. */
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !layersAdded) return;
    for (const t of plan.tracts) {
      map.setFeatureState({ source: SOURCE, id: t.tract_geoid_2020 }, { status: statusFor(t) });
    }
    markersRef.current.forEach((m) => m.remove());
    markersRef.current = plan.sites.map((site) => {
      const el = document.createElement("div");
      el.textContent = String(site.visit_order);
      el.setAttribute("aria-hidden", "true");
      el.style.cssText =
        "width:26px;height:26px;border-radius:50%;background:#12241f;color:#fff;border:2px solid #fff;" +
        "display:flex;align-items:center;justify-content:center;font:600 13px/1 system-ui,sans-serif;" +
        "box-shadow:0 1px 3px rgba(0,0,0,.45);";
      return new maplibregl.Marker({ element: el }).setLngLat([site.lon, site.lat]).addTo(map);
    });
  }, [plan, layersAdded]);

  return (
    <div>
      <div
        ref={containerRef}
        role="application"
        aria-label={`Map of Santa Clara County neighborhoods showing which are within ${plan.distance_miles} miles of the ${plan.k_sites} chosen clinic stops. The same information is listed in the stops and neighborhoods below.`}
        className="h-[360px] w-full overflow-hidden rounded-[var(--radius-lg)] border border-[var(--color-border)] bg-[var(--color-surface-muted,#f3f5f4)] sm:h-[460px]"
      />
      {boundaries.isError && (
        <p role="alert" className="mt-2 text-sm text-[var(--color-text-secondary)]">
          The map outlines could not load. The stops and ranked neighborhoods below still show the full result.
        </p>
      )}
      <p className="mt-2 text-xs text-[var(--color-text-secondary)]">
        Large rural neighborhoods look bigger on a map than the number of people who live in them. The ranked list
        below shows how many residents each one has.
      </p>
      <ul className="mt-3 grid gap-x-6 gap-y-1.5 text-sm text-[var(--color-text-secondary)] sm:grid-cols-2" aria-label="Map key">
        {(Object.keys(STATUS_STYLE) as Status[]).map((key) => (
          <li key={key} className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className="inline-block h-4 w-6 flex-none rounded-sm border border-[var(--color-border-strong)]"
              style={{
                background:
                  key === "left_out"
                    ? `repeating-linear-gradient(135deg, ${STATUS_STYLE.left_out.color} 0 3px, #a4530f 3px 4.5px)`
                    : STATUS_STYLE[key].color,
              }}
            />
            {STATUS_STYLE[key].label}
          </li>
        ))}
        <li className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="inline-flex h-5 w-5 flex-none items-center justify-center rounded-full border-2 border-white bg-[#12241f] text-[11px] font-semibold text-white"
          >
            1
          </span>
          Chosen clinic stop, numbered in the order to start
        </li>
      </ul>
    </div>
  );
}
