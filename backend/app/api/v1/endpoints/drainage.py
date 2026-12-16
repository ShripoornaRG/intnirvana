"""
Drainage Network endpoints  (Drainage Dataset Integration)
──────────────────────────────────────────────────────────
Exposes the ML-trained model's drainage dataset outputs:

  GET  /drainage/segments          – raw drain-segment records (filterable)
  GET  /drainage/layer             – GeoJSON LineString map layer
  GET  /drainage/cells             – per-cell hydraulic feature aggregates
  GET  /drainage/health            – city-wide network health summary
  GET  /drainage/zones             – zone-level drainage statistics
  POST /drainage/intervention      – run drainage intervention scenario
                                     (fix chokes, desilt, clear encroachment, etc.)
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.schemas.drainage import (
    CellDrainageListResponse,
    DrainageGeoJSONLayer,
    DrainageHealthSummary,
    DrainageInterventionRequest,
    DrainageInterventionResult,
    DrainSegmentListResponse,
    ZoneDrainageStat,
)
from app.services.drainage_service import drainage_service

router = APIRouter()


# ---------------------------------------------------------------------------
# 1. Raw drain segments
# ---------------------------------------------------------------------------

@router.get(
    "/segments",
    response_model=DrainSegmentListResponse,
    summary="List drain segments",
)
async def list_drain_segments(
    drain_type: Annotated[
        str | None,
        Query(description="Filter by drain type: primary | secondary | tertiary"),
    ] = None,
    min_silt: Annotated[
        float | None,
        Query(description="Minimum silt fraction threshold (0.0–0.75)"),
    ] = None,
    choke_only: Annotated[
        bool,
        Query(description="Return only segments with culvert choke-points"),
    ] = False,
    encroached_only: Annotated[
        bool,
        Query(description="Return only encroached segments"),
    ] = False,
    limit: Annotated[int, Query(ge=1, le=2000)] = 500,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DrainSegmentListResponse:
    """
    Return drain segment records from the ML drainage dataset.

    The dataset contains ~5 700 segments across primary (rajakaluves),
    secondary (ward-level), and tertiary (roadside) drains.
    Real primary drain alignments are traced from BBMP valley maps;
    secondary and tertiary alignments are simulated.
    """
    return drainage_service.get_segments(
        drain_type=drain_type,
        min_silt=min_silt,
        choke_only=choke_only,
        encroached_only=encroached_only,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# 2. GeoJSON map layer
# ---------------------------------------------------------------------------

@router.get(
    "/layer",
    response_model=DrainageGeoJSONLayer,
    summary="Drainage network GeoJSON layer",
)
async def get_drainage_layer(
    drain_type: Annotated[
        str | None,
        Query(description="primary | secondary | tertiary (None = all types)"),
    ] = None,
    min_silt: Annotated[
        float | None,
        Query(description="Only include segments with silt_fraction ≥ this value"),
    ] = None,
    choke_only: Annotated[
        bool,
        Query(description="Only include segments with culvert choke-points"),
    ] = False,
    limit: Annotated[
        int,
        Query(ge=1, le=5000, description="Maximum segments to return (prioritizes primary/choke/silted)"),
    ] = 800,
) -> DrainageGeoJSONLayer:
    """
    Return the SWD drainage network as a GeoJSON FeatureCollection
    of LineString features, one per ~250 m segment.

    Each feature carries hydraulic properties:
    silt_fraction, capacity_m3s, choke_point, encroached, etc.
    Suitable for rendering on the map as a coloured drain overlay.
    """
    return drainage_service.get_drainage_geojson(
        drain_type=drain_type,
        min_silt=min_silt,
        choke_only=choke_only,
        limit=limit,
    )


# ---------------------------------------------------------------------------
# 3. Per-cell drainage feature aggregates
# ---------------------------------------------------------------------------

@router.get(
    "/cells",
    response_model=CellDrainageListResponse,
    summary="Per-cell drainage feature aggregates",
)
async def get_cell_drainage(
    cell_ids: Annotated[
        str | None,
        Query(description="Comma-separated list of cell_ids to retrieve (None = all)"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CellDrainageListResponse:
    """
    Return per-cell drainage feature aggregates used by the flood model.

    Each row corresponds to a ~1 km² grid cell and contains:
    drain_capacity_mm_hr, drain_silt_index, drain_density_km_per_km2,
    drain_encroached_frac, culvert_choke_points, primary_load_index, etc.
    These are the exact features fed into the trained ML model.
    """
    ids = [c.strip() for c in cell_ids.split(",")] if cell_ids else None
    return drainage_service.get_cell_drainage(
        cell_ids=ids,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# 4. City-wide health summary
# ---------------------------------------------------------------------------

@router.get(
    "/health",
    response_model=DrainageHealthSummary,
    summary="City-wide drainage network health summary",
)
async def get_drainage_health() -> DrainageHealthSummary:
    """
    Return aggregate health statistics for the entire Bengaluru SWD network:
    total length by tier, % silted / encroached / choked, mean capacity,
    capacity utilisation, and count of overloaded primary segments.
    """
    return drainage_service.get_health_summary()


# ---------------------------------------------------------------------------
# 5. Zone-level drainage statistics
# ---------------------------------------------------------------------------

@router.get(
    "/zones",
    response_model=list[ZoneDrainageStat],
    summary="Zone-level drainage statistics",
)
async def get_zone_drainage_stats(
    rain_mm: Annotated[
        float,
        Query(description="Rainfall scenario for attaching flood risk (mm)"),
    ] = 100.0,
) -> list[ZoneDrainageStat]:
    """
    Return drainage statistics aggregated per BBMP zone, including
    mean drain capacity, silt index, encroachment fraction, choke-point count,
    primary-drain load index, and mean flood probability at the given rainfall.

    Zones are sorted by descending flood risk score.
    """
    return drainage_service.get_zone_stats(rain_mm=rain_mm)


# ---------------------------------------------------------------------------
# 6. Drainage intervention scenario
# ---------------------------------------------------------------------------

@router.post(
    "/intervention",
    response_model=DrainageInterventionResult,
    summary="Run a drainage intervention scenario",
)
async def run_drainage_intervention(
    body: DrainageInterventionRequest,
) -> DrainageInterventionResult:
    """
    Evaluate the city-wide (or zone-specific) flood-risk reduction achieved
    by one or more drainage interventions using the trained ML model.

    **Supported interventions:**
    | Parameter | Effect |
    |---|---|
    | `drain_capacity_boost_pct` | Upsize / add new drain pipes (% capacity increase) |
    | `desilting` | Desilt drains → silt index reduced to 30 % of current |
    | `fix_choke_points` | Replace undersized culverts, restoring full capacity |
    | `clear_encroachment` | Remove encroachments, restoring drain width / capacity |
    | `green_cover_increase` | Convert impervious surface to permeable / green area |

    Returns before/after flood cell counts, population protected,
    and zone-level breakdowns.
    """
    return drainage_service.run_intervention(body)
