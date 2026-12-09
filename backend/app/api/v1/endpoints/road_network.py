"""
Road-Network endpoints  (Section 4.4 of README)
────────────────────────────────────────────────
Exposes the OSMnx/NetworkX road-graph as REST APIs:
  • Graph summary (nodes, edges, connected components)
  • Shortest / fastest route between two points
  • Road segment details and risk scores
  • Critical road rankings
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_data_admin
from app.core.database import get_db
from app.schemas.road_network import (
    BenchmarkCompareRequest,
    BenchmarkCompareResponse,
    GraphBuildRequest,
    GraphSummaryResponse,
    RouteRequest,
    RouteResponse,
    RoadSegmentResponse,
    CriticalRoadsResponse,
    SafeRouteRequest,
    SafeRouteResponse,
)
from app.services.chance_routing_service import ChanceRoutingService
from app.services.road_network_service import RoadNetworkService

router = APIRouter()


# ---------------------------------------------------------------------------
# Graph meta
# ---------------------------------------------------------------------------

@router.post(
    "/build",
    response_model=GraphSummaryResponse,
    summary="Download and cache the OSM road graph for an area",
)
async def build_graph(
    body: GraphBuildRequest = GraphBuildRequest(),
    _: None = Depends(require_data_admin),
    db: AsyncSession = Depends(get_db),
) -> GraphSummaryResponse:
    """Explicitly fetch drivable roads from OpenStreetMap for the selected area."""
    service = RoadNetworkService(db)
    try:
        return await service.build_graph(body.bbox)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get(
    "/summary",
    response_model=GraphSummaryResponse,
    summary="Road-graph summary statistics",
)
async def graph_summary(
    db: AsyncSession = Depends(get_db),
) -> GraphSummaryResponse:
    """
    Return high-level statistics about the loaded Bengaluru road graph:
    node count, edge count, connected components, etc.
    """
    service = RoadNetworkService(db)
    return await service.get_graph_summary()


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------


@router.post(
    "/route",
    response_model=RouteResponse,
    summary="Calculate shortest / fastest route",
)
async def calculate_route(
    body: RouteRequest,
    db: AsyncSession = Depends(get_db),
) -> RouteResponse:
    """
    Find the optimal route between an origin and destination using
    Dijkstra's or A* algorithm.

    - **weight**: `length` (shortest distance) or `travel_time` (fastest)
    - Returns the route geometry as a GeoJSON LineString plus metadata.
    """
    service = RoadNetworkService(db)
    result = await service.calculate_route(body)
    if result is None:
        raise HTTPException(status_code=404, detail="No route found between the given points.")
    return result


@router.post(
    "/safe-route",
    response_model=SafeRouteResponse,
    summary="Vehicle-aware chance-constrained & CVaR safe routing (Module C)",
)
async def calculate_safe_route(
    body: SafeRouteRequest,
    db: AsyncSession = Depends(get_db),
) -> SafeRouteResponse:
    """
    Compute 3 Pareto-meaningful route options (Safest, Balanced CVaR, Fastest)
    using Module A probabilistic SCS-CN ponding depth, Module B Bayesian report
    fusion, and vehicle-specific wading-depth chance constraints.
    """
    service = ChanceRoutingService(db)
    result = await service.compute_safe_routes(body)
    if result is None:
        raise HTTPException(status_code=404, detail="No safe route found between the given points.")
    return result


@router.post(
    "/compare-methods",
    response_model=BenchmarkCompareResponse,
    summary="Benchmark Dijkstra vs Risk-Weighted vs Chance-Constrained CVaR",
)
async def compare_routing_methods(
    body: BenchmarkCompareRequest,
    db: AsyncSession = Depends(get_db),
) -> BenchmarkCompareResponse:
    """Compare baseline and proposed probabilistic routing across rainfall scenarios."""
    service = ChanceRoutingService(db)
    result = await service.compare_methods(body)
    if result is None:
        raise HTTPException(status_code=404, detail="Could not benchmark given coordinates.")
    return result


# ---------------------------------------------------------------------------
# Road segments
# ---------------------------------------------------------------------------


@router.get(
    "/segments",
    response_model=list[RoadSegmentResponse],
    summary="List road segments with risk scores",
)
async def list_road_segments(
    min_risk_score: float = Query(0.0, ge=0.0, le=1.0, description="Filter by minimum flood-risk score"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[RoadSegmentResponse]:
    """
    Return road segments ordered by flood-risk score (descending).
    Scores are produced by the susceptibility model and combined with
    network-centrality metrics.
    """
    service = RoadNetworkService(db)
    return await service.list_segments(min_risk_score=min_risk_score, limit=limit, offset=offset)


@router.get(
    "/segments/{segment_id}",
    response_model=RoadSegmentResponse,
    summary="Get a single road segment",
)
async def get_road_segment(
    segment_id: int,
    db: AsyncSession = Depends(get_db),
) -> RoadSegmentResponse:
    """Fetch details for a specific road segment by its database ID."""
    service = RoadNetworkService(db)
    segment = await service.get_segment(segment_id)
    if segment is None:
        raise HTTPException(status_code=404, detail="Road segment not found.")
    return segment


# ---------------------------------------------------------------------------
# Critical roads
# ---------------------------------------------------------------------------


@router.get(
    "/critical-roads",
    response_model=CriticalRoadsResponse,
    summary="Ranked list of critical road segments",
)
async def critical_roads(
    top_n: int = Query(20, ge=1, le=200, description="Number of top critical roads to return"),
    db: AsyncSession = Depends(get_db),
) -> CriticalRoadsResponse:
    """
    Return the top-N most critical road segments ranked by a composite score
    based on available risk scores and network betweenness centrality.
    Hospital impact and affected-origin counts are null until suitable
    facility/origin analysis data is available.
    """
    service = RoadNetworkService(db)
    return await service.get_critical_roads(top_n=top_n)
