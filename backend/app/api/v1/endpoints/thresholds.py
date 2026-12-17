"""
Threshold & Capacity endpoints (P0)
───────────────────────────────────
Exposes area-specific rainfall thresholds and composite drainage capacity:
  GET /threshold/layer     – GeoJSON layer of minimum rainfall (mm) triggering flood per cell
  GET /threshold/capacity  – GeoJSON layer of composite drainage + absorption capacity (mm/hr)
  GET /threshold/summary   – Merged city-wide stats, top 20 critical cells, and zone breakdown
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.schemas.thresholds import CapacityLayerResponse, ThresholdLayerResponse
from app.services.threshold_service import threshold_service

router = APIRouter()


@router.get(
    "/layer",
    response_model=ThresholdLayerResponse,
    summary="GeoJSON layer of per-cell flood rainfall thresholds",
)
def get_threshold_layer(
    zone: Annotated[
        str | None,
        Query(description="Optional BBMP zone filter (e.g. 'Mahadevapura')"),
    ] = None,
    bbox: Annotated[
        str | None,
        Query(description="Optional bounding box: lat_min,lon_min,lat_max,lon_max"),
    ] = None,
) -> ThresholdLayerResponse:
    """
    Return a GeoJSON FeatureCollection where each ~1 km² cell carries its
    ``threshold_rain_mm`` (minimum 24-hour rainfall at which flooding is
    predicted), ``safety_margin_mm``, ``vulnerability_band``, and
    ``effective_capacity_mm_hr``.
    """
    return threshold_service.compute_thresholds(zone=zone, bbox=bbox)


@router.get(
    "/capacity",
    response_model=CapacityLayerResponse,
    summary="GeoJSON layer of per-cell composite drainage capacity",
)
def get_capacity_layer(
    zone: Annotated[
        str | None,
        Query(description="Optional BBMP zone filter"),
    ] = None,
) -> CapacityLayerResponse:
    """
    Return a GeoJSON FeatureCollection scoring how much rainfall (mm/hr) each
    cell can absorb and drain, combining silt-adjusted drain capacity, soil
    infiltration, and a low-lying terrain ponding penalty.
    """
    return threshold_service.compute_capacity_scores(zone=zone)


@router.get(
    "/summary",
    summary="Merged threshold & capacity summary with top 20 critical cells",
)
def get_threshold_summary() -> dict[str, Any]:
    """
    Return city-wide threshold and capacity statistics, the 20 most vulnerable
    cells (lowest rainfall threshold), and a zone-by-zone breakdown.
    """
    return threshold_service.get_summary()
