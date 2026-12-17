"""
Threshold & Capacity Service (P0)
─────────────────────────────────
Computes:
  1. Per-cell critical rainfall threshold (minimum 24 h rain in mm that triggers
     a predicted flood for each ~1 km² grid cell).
  2. Per-cell composite drainage + soil absorption capacity score (how much
     rainfall per hour an area can handle before ponding/flooding).
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from app.schemas.thresholds import (
    CapacityLayerResponse,
    ThresholdLayerResponse,
)
from app.services.map_service import parse_bbox
from app.services.ml_service import DLAT, DLON, MLService, ml_service

logger = logging.getLogger(__name__)

RAIN_STEPS_MM = [20, 30, 40, 50, 60, 75, 90, 100, 120, 150, 180, 200, 250, 300]
MONSOON_90TH_MM = 120.0
FLOOD_PROB_THRESHOLD = 0.265


def _vulnerability_band(threshold_mm: float) -> str:
    if threshold_mm < 60:
        return "Critical"
    if threshold_mm < 100:
        return "High"
    if threshold_mm < 150:
        return "Medium"
    if threshold_mm < 200:
        return "Low"
    return "Very Low"


def _capacity_label(comp_cap: float) -> str:
    if comp_cap < 10:
        return "Very Low"
    if comp_cap < 20:
        return "Low"
    if comp_cap < 35:
        return "Moderate"
    if comp_cap < 55:
        return "Good"
    return "High"


def _cell_polygon(lat: float, lon: float) -> list[list[float]]:
    return [
        [round(lon - DLON, 6), round(lat - DLAT, 6)],
        [round(lon + DLON, 6), round(lat - DLAT, 6)],
        [round(lon + DLON, 6), round(lat + DLAT, 6)],
        [round(lon - DLON, 6), round(lat + DLAT, 6)],
        [round(lon - DLON, 6), round(lat - DLAT, 6)],
    ]


class ThresholdService:
    """Service for per-cell flood rainfall thresholds and composite capacity scores."""

    def __init__(self) -> None:
        self.ml: MLService = ml_service
        self._threshold_cache: pd.DataFrame | None = None

    def _compute_all_thresholds_df(self) -> pd.DataFrame:
        """Compute threshold_rain_mm for all grid cells (cached in memory)."""
        if self._threshold_cache is not None:
            return self._threshold_cache

        grid = self.ml.grid_df
        if grid.empty:
            return pd.DataFrame()

        base = grid[
            [
                "cell_id",
                "lat",
                "lon",
                "zone",
                "drain_capacity_mm_hr",
                "drain_silt_index",
                "drain_lined_frac",
                "impervious_frac",
                "low_lying_m",
                "pop_density_per_km2",
                "dist_hospital_km",
            ]
        ].copy()

        predictor = self.ml.get_predictor()
        thresholds: dict[str, float] = {}

        if predictor is not None:
            try:
                # Sweep rainfall steps and record the lowest rainfall that triggers flood_predicted == 1
                for r in RAIN_STEPS_MM:
                    scen = predictor.scenario(rain_24h_mm=float(r))
                    flooded_cells = scen.loc[scen["flood_predicted"] == 1, "cell_id"]
                    for cid in flooded_cells:
                        if cid not in thresholds:
                            thresholds[str(cid)] = float(r)
                base["threshold_rain_mm"] = [
                    thresholds.get(str(cid), 300.0) for cid in base["cell_id"]
                ]
                self._threshold_cache = base
                return base
            except Exception as exc:
                logger.warning("Live predictor threshold sweep failed (%s); using tabular fallback.", exc)

        # Tabular fallback using precomputed cell_risk_scores.csv (50, 100, 150, 200 mm)
        scores = self.ml.scores_df
        if not scores.empty and "scenario_rain_24h_mm" in scores.columns:
            piv = scores.pivot_table(
                index="cell_id",
                columns="scenario_rain_24h_mm",
                values="flood_probability",
                aggfunc="first",
            )
            rain_cols = sorted([c for c in piv.columns if isinstance(c, (int, float))])
            for cid, row in piv.iterrows():
                t_val = 300.0
                prev_r = 0.0
                prev_p = 0.0
                for r_val in rain_cols:
                    p_val = float(row[r_val]) if pd.notna(row[r_val]) else 0.0
                    if p_val >= FLOOD_PROB_THRESHOLD:
                        if p_val > prev_p:
                            frac = (FLOOD_PROB_THRESHOLD - prev_p) / (p_val - prev_p)
                            interp = prev_r + (float(r_val) - prev_r) * frac
                            t_val = float(np.clip(interp, prev_r, float(r_val)))
                        else:
                            t_val = float(r_val)
                        break
                    prev_r = float(r_val)
                    prev_p = p_val
                thresholds[str(cid)] = round(t_val, 1)

        base["threshold_rain_mm"] = [
            thresholds.get(str(cid), 300.0) for cid in base["cell_id"]
        ]
        self._threshold_cache = base
        return base

    def compute_thresholds(
        self,
        zone: str | None = None,
        bbox: str | None = None,
    ) -> ThresholdLayerResponse:
        """Return GeoJSON FeatureCollection of per-cell rainfall thresholds and stats."""
        df = self._compute_all_thresholds_df()
        if df.empty:
            return ThresholdLayerResponse(
                type="FeatureCollection",
                features=[],
                stats={"total_cells": 0},
            )

        if zone:
            df = df[df["zone"] == zone]

        if bbox:
            lat_min, lon_min, lat_max, lon_max = parse_bbox(bbox)
            df = df[
                (df["lat"] >= lat_min)
                & (df["lat"] <= lat_max)
                & (df["lon"] >= lon_min)
                & (df["lon"] <= lon_max)
            ]

        if df.empty:
            return ThresholdLayerResponse(
                type="FeatureCollection",
                features=[],
                stats={"total_cells": 0},
            )

        features: list[dict[str, Any]] = []
        band_counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Very Low": 0}
        threshold_vals: list[float] = []

        for row in df.itertuples(index=False):
            lat = float(row.lat)
            lon = float(row.lon)
            t_mm = round(float(row.threshold_rain_mm), 1)
            margin = round(t_mm - MONSOON_90TH_MM, 1)
            band = _vulnerability_band(t_mm)
            band_counts[band] += 1
            threshold_vals.append(t_mm)

            drain_cap = float(getattr(row, "drain_capacity_mm_hr", 6.0) or 6.0)
            silt = float(getattr(row, "drain_silt_index", 0.5) or 0.5)
            eff_cap = round(drain_cap * (1.0 - 0.45 * silt), 2)
            cid = str(row.cell_id)
            zone_val = str(getattr(row, "zone", "Central") or "Central")
            pop_val = round(float(getattr(row, "pop_density_per_km2", 0.0) or 0.0), 1)
            hosp_val = round(float(getattr(row, "dist_hospital_km", 0.0) or 0.0), 2)

            features.append(
                {
                    "type": "Feature",
                    "id": cid,
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [_cell_polygon(lat, lon)],
                    },
                    "properties": {
                        "cell_id": cid,
                        "zone": zone_val,
                        "threshold_rain_mm": t_mm,
                        "safety_margin_mm": margin,
                        "vulnerability_band": band,
                        "effective_capacity_mm_hr": eff_cap,
                        "drain_capacity_mm_hr": round(drain_cap, 2),
                        "drain_silt_index": round(silt, 3),
                        "pop_density_per_km2": pop_val,
                        "dist_hospital_km": hosp_val,
                    },
                }
            )

        n = len(threshold_vals)
        arr = np.asarray(threshold_vals, dtype=float)
        stats = {
            "total_cells": n,
            "min_threshold_mm": round(float(arr.min()), 1),
            "max_threshold_mm": round(float(arr.max()), 1),
            "median_threshold_mm": round(float(np.median(arr)), 1),
            "mean_threshold_mm": round(float(arr.mean()), 1),
            "count_critical": band_counts["Critical"],
            "count_high": band_counts["High"],
            "count_medium": band_counts["Medium"],
            "count_low": band_counts["Low"],
            "count_very_low": band_counts["Very Low"],
            "pct_critical": round(100.0 * band_counts["Critical"] / n, 1),
            "pct_high": round(100.0 * band_counts["High"] / n, 1),
            "pct_medium": round(100.0 * band_counts["Medium"] / n, 1),
            "pct_low": round(100.0 * band_counts["Low"] / n, 1),
            "pct_very_low": round(100.0 * band_counts["Very Low"] / n, 1),
        }
        return ThresholdLayerResponse(type="FeatureCollection", features=features, stats=stats)

    def compute_capacity_scores(self, zone: str | None = None) -> CapacityLayerResponse:
        """Compute composite drainage + soil absorption capacity score per grid cell."""
        grid = self.ml.grid_df
        if grid.empty:
            return CapacityLayerResponse(
                type="FeatureCollection",
                features=[],
                stats={"total_cells": 0},
            )

        df = grid if not zone else grid[grid["zone"] == zone]
        if df.empty:
            return CapacityLayerResponse(
                type="FeatureCollection",
                features=[],
                stats={"total_cells": 0},
            )

        features: list[dict[str, Any]] = []
        label_counts = {"Very Low": 0, "Low": 0, "Moderate": 0, "Good": 0, "High": 0}
        caps: list[float] = []

        for _, row in df.iterrows():
            lat = float(row["lat"])
            lon = float(row["lon"])
            drain_cap = float(row.get("drain_capacity_mm_hr", 6.0))
            silt = float(row.get("drain_silt_index", 0.5))
            lined = float(row.get("drain_lined_frac", 0.0))
            imperv = float(row.get("impervious_frac", 0.6))
            low_lying = float(row.get("low_lying_m", 0.0))

            effective_cap = drain_cap * (1.0 - 0.45 * silt) * (1.0 + 0.2 * lined)
            soil_absorption = (1.0 - imperv) * 18.0
            ponding_penalty = 1.0 / (1.0 + max(0.0, low_lying) * 0.08)
            composite = (effective_cap + soil_absorption) * ponding_penalty
            label = _capacity_label(composite)

            label_counts[label] += 1
            caps.append(composite)
            cid = str(row["cell_id"])

            features.append(
                {
                    "type": "Feature",
                    "id": cid,
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [_cell_polygon(lat, lon)],
                    },
                    "properties": {
                        "cell_id": cid,
                        "zone": str(row.get("zone", "Central")),
                        "drain_capacity_mm_hr": round(drain_cap, 2),
                        "effective_capacity_mm_hr": round(effective_cap, 2),
                        "soil_absorption_mm_hr": round(soil_absorption, 2),
                        "ponding_penalty": round(ponding_penalty, 3),
                        "composite_capacity_mm": round(composite, 2),
                        "capacity_label": label,
                    },
                }
            )

        n = len(caps)
        arr = np.asarray(caps, dtype=float)
        stats = {
            "total_cells": n,
            "min_capacity": round(float(arr.min()), 2),
            "max_capacity": round(float(arr.max()), 2),
            "median_capacity": round(float(np.median(arr)), 2),
            "mean_capacity": round(float(arr.mean()), 2),
            "count_very_low": label_counts["Very Low"],
            "count_low": label_counts["Low"],
            "count_moderate": label_counts["Moderate"],
            "count_good": label_counts["Good"],
            "count_high": label_counts["High"],
            "pct_very_low": round(100.0 * label_counts["Very Low"] / n, 1),
            "pct_low": round(100.0 * label_counts["Low"] / n, 1),
            "pct_moderate": round(100.0 * label_counts["Moderate"] / n, 1),
            "pct_good": round(100.0 * label_counts["Good"] / n, 1),
            "pct_high": round(100.0 * label_counts["High"] / n, 1),
        }
        return CapacityLayerResponse(type="FeatureCollection", features=features, stats=stats)

    def get_summary(self) -> dict[str, Any]:
        """Return merged threshold + capacity stats, top 20 critical cells, and zone breakdown."""
        thresh_res = self.compute_thresholds()
        cap_res = self.compute_capacity_scores()

        cap_by_cell = {
            f["properties"]["cell_id"]: f["properties"]
            for f in cap_res.features
        }

        all_cells = []
        for f in thresh_res.features:
            p = f["properties"]
            cid = p["cell_id"]
            c_props = cap_by_cell.get(cid, {})
            all_cells.append(
                {
                    "cell_id": cid,
                    "zone": p["zone"],
                    "threshold_rain_mm": p["threshold_rain_mm"],
                    "safety_margin_mm": p["safety_margin_mm"],
                    "vulnerability_band": p["vulnerability_band"],
                    "effective_capacity_mm_hr": p["effective_capacity_mm_hr"],
                    "composite_capacity_mm": c_props.get("composite_capacity_mm", 0.0),
                    "capacity_label": c_props.get("capacity_label", "Unknown"),
                    "pop_density_per_km2": p.get("pop_density_per_km2", 0.0),
                }
            )

        all_cells.sort(key=lambda x: (x["threshold_rain_mm"], x["composite_capacity_mm"]))
        top_20_critical = all_cells[:20]

        # Zone-level breakdown
        df_cells = pd.DataFrame(all_cells)
        zone_breakdown: list[dict[str, Any]] = []
        if not df_cells.empty:
            for z, grp in df_cells.groupby("zone"):
                zone_breakdown.append(
                    {
                        "zone": str(z),
                        "total_cells": len(grp),
                        "median_threshold_mm": round(float(grp["threshold_rain_mm"].median()), 1),
                        "min_threshold_mm": round(float(grp["threshold_rain_mm"].min()), 1),
                        "critical_cells": int((grp["vulnerability_band"] == "Critical").sum()),
                        "high_risk_cells": int((grp["vulnerability_band"].isin(["Critical", "High"])).sum()),
                        "mean_composite_capacity_mm": round(float(grp["composite_capacity_mm"].mean()), 2),
                    }
                )
            zone_breakdown.sort(key=lambda z: z["median_threshold_mm"])

        return {
            "threshold_stats": thresh_res.stats,
            "capacity_stats": cap_res.stats,
            "top_critical_cells": top_20_critical,
            "zone_breakdown": zone_breakdown,
        }


threshold_service = ThresholdService()
