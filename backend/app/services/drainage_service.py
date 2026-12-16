"""
Drainage Service
────────────────
Reads and serves data from the ML drainage dataset:

  ml/data/drainage/drain_segments.csv   – ~5 700 segment rows
  ml/data/drainage/cell_drainage.csv    – 881 per-cell drainage features
  ml/models/flood_model.joblib          – trained model (supports drainage interventions)

New drainage interventions exposed by the trained model (predict.py):
  - fix_choke_points     : replace undersized culverts → restore capacity
  - clear_encroachment   : remove encroachments → restore drain width / capacity
  - desilting            : reduce silt index to 30 % of original
  - drain_capacity_boost_pct : % increase in hydraulic capacity (new pipes / upsizing)
  - green_cover_increase : fraction of impervious area greened (reduces runoff)
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.services.ml_service import MLService, ml_service, find_ml_root
from app.schemas.drainage import (
    CellDrainageFeatures,
    CellDrainageListResponse,
    DrainageGeoJSONLayer,
    DrainageHealthSummary,
    DrainageInterventionRequest,
    DrainageInterventionResult,
    DrainSegment,
    DrainSegmentListResponse,
    ZoneDrainageStat,
)

logger = logging.getLogger(__name__)

# Coordinate helpers (matches ml_service constants)
_CITY_CENTER = (12.9716, 77.5946)
_LAT0, _LON0 = _CITY_CENTER


class DrainageService:
    """Service layer for the SWD (storm-water drain) network dataset."""

    def __init__(self) -> None:
        self.ml_root = find_ml_root()
        self._segments_df: pd.DataFrame | None = None
        self._cell_drainage_df: pd.DataFrame | None = None
        self.ml: MLService = ml_service

    # ------------------------------------------------------------------
    # Raw data loaders
    # ------------------------------------------------------------------

    @property
    def segments_df(self) -> pd.DataFrame:
        """Lazy-load drain segments CSV."""
        if self._segments_df is None:
            path = self.ml_root / "data" / "drainage" / "drain_segments.csv"
            if path.is_file():
                self._segments_df = pd.read_csv(path)
                logger.info("Loaded %d drain segments from %s", len(self._segments_df), path)
            else:
                self._segments_df = pd.DataFrame()
                logger.warning("drain_segments.csv not found at %s", path)
        return self._segments_df

    @property
    def cell_drainage_df(self) -> pd.DataFrame:
        """Lazy-load per-cell drainage aggregates CSV."""
        if self._cell_drainage_df is None:
            path = self.ml_root / "data" / "drainage" / "cell_drainage.csv"
            if path.is_file():
                self._cell_drainage_df = pd.read_csv(path)
                logger.info("Loaded %d cell-drainage rows from %s", len(self._cell_drainage_df), path)
            else:
                self._cell_drainage_df = pd.DataFrame()
                logger.warning("cell_drainage.csv not found at %s", path)
        return self._cell_drainage_df

    # ------------------------------------------------------------------
    # Segment-level endpoints
    # ------------------------------------------------------------------

    def get_segments(
        self,
        drain_type: str | None = None,
        min_silt: float | None = None,
        choke_only: bool = False,
        encroached_only: bool = False,
        limit: int = 500,
        offset: int = 0,
    ) -> DrainSegmentListResponse:
        """Return filtered drain segments."""
        df = self.segments_df
        if df.empty:
            return DrainSegmentListResponse(total=0, segments=[])

        if drain_type:
            df = df[df["drain_type"] == drain_type]
        if min_silt is not None:
            df = df[df["silt_fraction"] >= min_silt]
        if choke_only:
            df = df[df["choke_point"] == 1]
        if encroached_only:
            df = df[df["encroached"] == 1]

        total = len(df)
        page = df.iloc[offset : offset + limit]
        segments = []
        for _, row in page.iterrows():
            segments.append(
                DrainSegment(
                    segment_id=str(row.get("segment_id", "")),
                    drain_id=str(row.get("drain_id", "")),
                    drain_type=str(row.get("drain_type", "tertiary")),
                    seq=int(row.get("seq", 0)),
                    start_lat=float(row.get("start_lat", 0.0)),
                    start_lon=float(row.get("start_lon", 0.0)),
                    end_lat=float(row.get("end_lat", 0.0)),
                    end_lon=float(row.get("end_lon", 0.0)),
                    length_km=float(row.get("length_km", 0.0)),
                    width_m=float(row.get("width_m", 1.0)),
                    depth_m=float(row.get("depth_m", 0.5)),
                    lined=int(row.get("lined", 0)),
                    manning_n=float(row.get("manning_n", 0.03)),
                    bed_slope=float(row.get("bed_slope", 0.002)),
                    silt_fraction=float(row.get("silt_fraction", 0.3)),
                    years_since_desilting=float(row.get("years_since_desilting", 4.0)),
                    encroached=int(row.get("encroached", 0)),
                    culverts=int(row.get("culverts", 0)),
                    choke_point=int(row.get("choke_point", 0)),
                    capacity_m3s=float(row.get("capacity_m3s", 0.0)),
                    design_capacity_m3s=float(row.get("design_capacity_m3s", 0.0)),
                    source=str(row.get("source", "simulated")),
                )
            )
        return DrainSegmentListResponse(total=total, segments=segments)

    # ------------------------------------------------------------------
    # GeoJSON layer for map rendering
    # ------------------------------------------------------------------

    def get_drainage_geojson(
        self,
        drain_type: str | None = None,
        min_silt: float | None = None,
        choke_only: bool = False,
        limit: int | None = None,
    ) -> DrainageGeoJSONLayer:
        """Build a GeoJSON FeatureCollection of LineString drain segments."""
        df = self.segments_df
        if df.empty:
            return DrainageGeoJSONLayer(type="FeatureCollection", features=[])

        if drain_type:
            df = df[df["drain_type"] == drain_type]
        if min_silt is not None:
            df = df[df["silt_fraction"] >= min_silt]
        if choke_only:
            df = df[df["choke_point"] == 1]

        if limit is not None and len(df) > limit:
            # Prioritize primary drains, choke points, and highest siltation
            priority_map = {"primary": 0, "secondary": 1, "tertiary": 2}
            df = df.assign(
                _p=df["drain_type"].map(priority_map).fillna(3),
                _c=-df["choke_point"].fillna(0),
                _s=-df["silt_fraction"].fillna(0.0),
            ).sort_values(["_p", "_c", "_s"]).head(limit).drop(columns=["_p", "_c", "_s"])

        features = []
        for row in df.itertuples(index=False):
            start_lat = float(getattr(row, "start_lat", 0.0) or 0.0)
            start_lon = float(getattr(row, "start_lon", 0.0) or 0.0)
            end_lat = float(getattr(row, "end_lat", 0.0) or 0.0)
            end_lon = float(getattr(row, "end_lon", 0.0) or 0.0)
            silt = float(getattr(row, "silt_fraction", 0.3) or 0.0)
            cap = float(getattr(row, "capacity_m3s", 0.0) or 0.0)
            design_cap = float(getattr(row, "design_capacity_m3s", 1.0) or 1.0)
            utilisation = round(cap / max(design_cap, 0.001), 3)
            seg_id = str(getattr(row, "segment_id", ""))

            features.append(
                {
                    "type": "Feature",
                    "id": seg_id,
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [
                            [round(start_lon, 6), round(start_lat, 6)],
                            [round(end_lon, 6), round(end_lat, 6)],
                        ],
                    },
                    "properties": {
                        "segment_id": seg_id,
                        "drain_id": str(getattr(row, "drain_id", "")),
                        "drain_type": str(getattr(row, "drain_type", "tertiary")),
                        "length_km": float(getattr(row, "length_km", 0.0) or 0.0),
                        "width_m": float(getattr(row, "width_m", 1.0) or 1.0),
                        "depth_m": float(getattr(row, "depth_m", 0.5) or 0.5),
                        "lined": int(getattr(row, "lined", 0) or 0),
                        "silt_fraction": round(silt, 3),
                        "silt_risk": "high" if silt > 0.5 else ("medium" if silt > 0.3 else "low"),
                        "years_since_desilting": float(getattr(row, "years_since_desilting", 4.0) or 4.0),
                        "encroached": int(getattr(row, "encroached", 0) or 0),
                        "culverts": int(getattr(row, "culverts", 0) or 0),
                        "choke_point": int(getattr(row, "choke_point", 0) or 0),
                        "capacity_m3s": round(cap, 3),
                        "design_capacity_m3s": round(design_cap, 3),
                        "capacity_utilisation": utilisation,
                        "source": str(getattr(row, "source", "simulated")),
                    },
                }
            )

        return DrainageGeoJSONLayer(type="FeatureCollection", features=features)

    # ------------------------------------------------------------------
    # Cell-level drainage features
    # ------------------------------------------------------------------

    def get_cell_drainage(
        self,
        cell_ids: list[str] | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> CellDrainageListResponse:
        """Return per-cell drainage feature rows (optionally filtered by cell_id)."""
        df = self.cell_drainage_df
        if df.empty:
            return CellDrainageListResponse(total=0, cells=[])

        if cell_ids:
            df = df[df["cell_id"].isin(cell_ids)]

        total = len(df)
        page = df.iloc[offset : offset + limit]
        cells = [
            CellDrainageFeatures(
                cell_id=str(row["cell_id"]),
                drain_len_primary_km=float(row.get("drain_len_primary_km", 0.0)),
                drain_len_secondary_km=float(row.get("drain_len_secondary_km", 0.0)),
                drain_len_tertiary_km=float(row.get("drain_len_tertiary_km", 0.0)),
                drain_density_km_per_km2=float(row.get("drain_density_km_per_km2", 0.0)),
                drain_capacity_mm_hr=float(row.get("drain_capacity_mm_hr", 6.0)),
                drain_silt_index=float(row.get("drain_silt_index", 0.5)),
                drain_lined_frac=float(row.get("drain_lined_frac", 0.0)),
                drain_encroached_frac=float(row.get("drain_encroached_frac", 0.0)),
                years_since_desilting=float(row.get("years_since_desilting", 4.0)),
                culvert_choke_points=int(row.get("culvert_choke_points", 0)),
                primary_load_index=float(row.get("primary_load_index", 0.0)),
                dist_primary_drain_km=float(row.get("dist_primary_drain_km", 5.0)),
                dist_any_drain_km=float(row.get("dist_any_drain_km", 1.0)),
            )
            for _, row in page.iterrows()
        ]
        return CellDrainageListResponse(total=total, cells=cells)

    # ------------------------------------------------------------------
    # Health summary
    # ------------------------------------------------------------------

    def get_health_summary(self) -> DrainageHealthSummary:
        """Compute city-wide drainage network health statistics."""
        seg = self.segments_df
        if seg.empty:
            return DrainageHealthSummary(
                total_segments=0, total_primary_km=0.0, total_secondary_km=0.0,
                total_tertiary_km=0.0, total_network_km=0.0, pct_silted_above_30pct=0.0,
                pct_encroached=0.0, pct_choke_points=0.0, mean_silt_fraction=0.0,
                mean_capacity_m3s=0.0, mean_design_capacity_m3s=0.0,
                capacity_utilisation_pct=0.0, high_load_primary_segments=0,
            )

        n = len(seg)
        prim = seg[seg["drain_type"] == "primary"]
        sec = seg[seg["drain_type"] == "secondary"]
        ter = seg[seg["drain_type"] == "tertiary"]

        mean_cap = float(seg["capacity_m3s"].mean())
        mean_design = float(seg["design_capacity_m3s"].mean())

        # Count overloaded primary segments (need cell_drainage for load_index)
        cell_df = self.cell_drainage_df
        high_load = int((cell_df["primary_load_index"] > 1.0).sum()) if not cell_df.empty else 0

        return DrainageHealthSummary(
            total_segments=n,
            total_primary_km=round(float(prim["length_km"].sum()), 2),
            total_secondary_km=round(float(sec["length_km"].sum()), 2),
            total_tertiary_km=round(float(ter["length_km"].sum()), 2),
            total_network_km=round(float(seg["length_km"].sum()), 2),
            pct_silted_above_30pct=round(100.0 * (seg["silt_fraction"] > 0.30).sum() / n, 1),
            pct_encroached=round(100.0 * seg["encroached"].sum() / n, 1),
            pct_choke_points=round(100.0 * seg["choke_point"].sum() / n, 1),
            mean_silt_fraction=round(float(seg["silt_fraction"].mean()), 3),
            mean_capacity_m3s=round(mean_cap, 3),
            mean_design_capacity_m3s=round(mean_design, 3),
            capacity_utilisation_pct=round(100.0 * mean_cap / max(mean_design, 1e-6), 1),
            high_load_primary_segments=high_load,
        )

    # ------------------------------------------------------------------
    # Zone-level drainage statistics
    # ------------------------------------------------------------------

    def get_zone_stats(self, rain_mm: float = 100.0) -> list[ZoneDrainageStat]:
        """Aggregate drainage features and flood risk per BBMP zone."""
        cell_df = self.cell_drainage_df
        grid_df = self.ml.grid_df
        scores_df = self.ml.scores_df

        if cell_df.empty or grid_df.empty:
            return []

        # Merge cell_drainage with grid_cells to get zone labels
        merged = pd.merge(grid_df[["cell_id", "zone"]], cell_df, on="cell_id", how="inner")

        # Attach flood probability at given rainfall
        if not scores_df.empty and "scenario_rain_24h_mm" in scores_df.columns:
            target_rain = min([50, 100, 150, 200], key=lambda x: abs(x - rain_mm))
            rain_scores = scores_df[scores_df["scenario_rain_24h_mm"] == target_rain][
                ["cell_id", "flood_probability"]
            ]
            merged = pd.merge(merged, rain_scores, on="cell_id", how="left")
            merged["flood_probability"] = merged["flood_probability"].fillna(0.05)
        else:
            merged["flood_probability"] = 0.05

        results = []
        for zone, group in merged.groupby("zone"):
            results.append(
                ZoneDrainageStat(
                    zone=str(zone),
                    cells=len(group),
                    mean_drain_capacity_mm_hr=round(float(group["drain_capacity_mm_hr"].mean()), 2),
                    mean_silt_index=round(float(group["drain_silt_index"].mean()), 3),
                    mean_encroached_frac=round(float(group["drain_encroached_frac"].mean()), 3),
                    total_choke_points=int(group["culvert_choke_points"].sum()),
                    mean_primary_load_index=round(float(group["primary_load_index"].mean()), 3),
                    flood_risk_score=round(float(group["flood_probability"].mean()), 4),
                )
            )
        results.sort(key=lambda z: -z.flood_risk_score)
        return results

    # ------------------------------------------------------------------
    # Drainage intervention scenario (uses live trained model)
    # ------------------------------------------------------------------

    def run_intervention(self, req: DrainageInterventionRequest) -> DrainageInterventionResult:
        """
        Run a drainage intervention scenario using the trained model.

        Supports all interventions from predict.py:
          drain_capacity_boost_pct, desilting, green_cover_increase,
          fix_choke_points, clear_encroachment
        """
        predictor = self.ml.get_predictor()
        grid = self.ml.grid_df

        zone_filter = req.zone
        cells = (
            list(grid[grid["zone"] == zone_filter]["cell_id"])
            if zone_filter and not grid.empty
            else None
        )

        if predictor is not None:
            try:
                base_df = predictor.scenario(
                    rain_24h_mm=req.rain_24h_mm,
                    peak_fraction=req.peak_fraction,
                    antecedent_3day_mm=req.antecedent_3day_mm,
                    month=req.month,
                    cells=cells,
                )
                sim_df = predictor.scenario(
                    rain_24h_mm=req.rain_24h_mm,
                    peak_fraction=req.peak_fraction,
                    antecedent_3day_mm=req.antecedent_3day_mm,
                    month=req.month,
                    drain_capacity_boost_pct=req.drain_capacity_boost_pct,
                    desilting=req.desilting,
                    green_cover_increase=req.green_cover_increase,
                    fix_choke_points=req.fix_choke_points,
                    clear_encroachment=req.clear_encroachment,
                    cells=cells,
                )
            except Exception as exc:
                logger.warning("Live predictor failed (%s); using tabular fallback", exc)
                predictor = None

        if predictor is None:
            # Tabular fallback using precomputed cell_risk_scores.csv
            base_df = self.ml._fallback_scenario_df(req.rain_24h_mm)
            if cells:
                base_df = base_df[base_df["cell_id"].isin(cells)]
            sim_df = base_df.copy()

            reduction = (
                req.drain_capacity_boost_pct * 0.003
                + (0.05 if req.desilting else 0.0)
                + req.green_cover_increase * 0.1
                + (0.04 if req.fix_choke_points else 0.0)
                + (0.03 if req.clear_encroachment else 0.0)
            )
            if reduction > 0:
                sim_df["flood_probability"] = (
                    sim_df["flood_probability"] - reduction
                ).clip(lower=0.0).round(4)
                sim_df["flood_predicted"] = (sim_df["flood_probability"] >= 0.265).astype(int)
                sim_df["people_at_risk"] = (
                    sim_df["flood_probability"] * sim_df["pop_density_per_km2"]
                ).round(0)

        # Ensure people_at_risk column exists
        for df_ in (base_df, sim_df):
            if "people_at_risk" not in df_.columns:
                df_["people_at_risk"] = (
                    df_["flood_probability"] * df_["pop_density_per_km2"]
                ).round(0)

        base_flooded = int(base_df["flood_predicted"].sum())
        sim_flooded = int(sim_df["flood_predicted"].sum())
        base_people = float(base_df["people_at_risk"].sum())
        sim_people = float(sim_df["people_at_risk"].sum())

        flood_reduction_pct = (
            round(100.0 * (base_flooded - sim_flooded) / max(base_flooded, 1), 2)
            if base_flooded > 0
            else 0.0
        )

        # Zone breakdown
        zone_records: list[dict] = []
        for z, group in sim_df.groupby("zone"):
            zone_records.append(
                {
                    "zone": str(z),
                    "mean_flood_prob": round(float(group["flood_probability"].mean()), 4),
                    "high_risk_cells": int((group["flood_probability"] >= 0.265).sum()),
                    "total_cells": len(group),
                    "people_at_risk": round(float(group["people_at_risk"].sum()), 0),
                }
            )
        zone_records.sort(key=lambda x: -x["mean_flood_prob"])

        top_cells = (
            sim_df.sort_values("flood_probability", ascending=False)
            .head(10)[
                ["cell_id", "lat", "lon", "zone", "flood_probability", "severity_class", "people_at_risk"]
            ]
            .to_dict(orient="records")
        )

        return DrainageInterventionResult(
            rain_24h_mm=req.rain_24h_mm,
            drain_capacity_boost_pct=req.drain_capacity_boost_pct,
            desilting=req.desilting,
            green_cover_increase=req.green_cover_increase,
            fix_choke_points=req.fix_choke_points,
            clear_encroachment=req.clear_encroachment,
            zone=req.zone,
            total_cells=len(sim_df),
            baseline_cells_flooded=base_flooded,
            scenario_cells_flooded=sim_flooded,
            cells_avoided=max(0, base_flooded - sim_flooded),
            baseline_people_at_risk=round(base_people, 0),
            scenario_people_at_risk=round(sim_people, 0),
            people_protected=round(max(0.0, base_people - sim_people), 0),
            flood_reduction_pct=flood_reduction_pct,
            zone_summary=zone_records,
            top_risk_cells=top_cells,
        )


# Singleton
drainage_service = DrainageService()
