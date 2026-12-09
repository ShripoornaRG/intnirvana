"""
Risk Analysis endpoints (P1 + P2)
─────────────────────────────────
Exposes advanced risk, timing, lake overflow, drain maintenance,
rainfall curve, and equity vulnerability analytics:

  POST /risk/multi-day        – P1: Multi-day cumulative rainfall & soil saturation risk
  POST /risk/onset-timing     – P1: Estimated hours to flood onset per affected cell
  POST /risk/lake-overflow    – P2: Lake overflow risk clusters and affected population
  GET  /risk/drain-priority   – P2: Ranked drain segments for BBMP maintenance
  GET  /risk/curve            – P2: Flood risk vs. rainfall curve (20 → 300 mm)
  GET  /risk/equity           – P2: Compound equity & hospital-access vulnerability index
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.schemas.risk_analysis import (
    DrainPriorityResponse,
    EquityResponse,
    FloodOnsetRequest,
    LakeOverflowRequest,
    LakeOverflowResponse,
    MultiDayRainRequest,
    MultiDayRiskResponse,
    OnsetTimingResponse,
    ReturnPeriodResponse,
    RiskCurveResponse,
)
from app.services.risk_analysis_service import risk_analysis_service

router = APIRouter()


@router.post(
    "/multi-day",
    response_model=MultiDayRiskResponse,
    summary="Multi-day cumulative rainfall flood risk (P1)",
)
async def assess_multi_day_risk(body: MultiDayRainRequest) -> MultiDayRiskResponse:
    """
    Assess flood risk from a sequence of 2–7 daily rainfall totals.
    Prior days (up to 3 days) feed ``antecedent_3day_mm`` to capture soil
    saturation, while the final day drives the peak storm prediction.
    """
    return risk_analysis_service.multi_day_risk(body)


@router.post(
    "/onset-timing",
    response_model=OnsetTimingResponse,
    summary="Estimate hours to flood onset per cell (P1)",
)
async def get_flood_onset_timing(body: FloodOnsetRequest) -> OnsetTimingResponse:
    """
    For cells predicted to flood at ``rain_24h_mm``, estimate how many hours
    from storm onset it takes for effective runoff to overwhelm local drainage
    capacity and terrain ponding storage.
    """
    return risk_analysis_service.flood_onset_timing(body)


@router.post(
    "/lake-overflow",
    response_model=LakeOverflowResponse,
    summary="Lake overflow risk assessment (P2)",
)
async def get_lake_overflow_risk(body: LakeOverflowRequest) -> LakeOverflowResponse:
    """
    Identify lake clusters likely to spill over at ``rain_mm`` and estimate
    the number of nearby grid cells and residents impacted.
    """
    return risk_analysis_service.lake_overflow_risk(body)


@router.get(
    "/drain-priority",
    response_model=DrainPriorityResponse,
    summary="Prioritised drain maintenance list for BBMP (P2)",
)
async def get_drain_priority_list(
    drain_type: Annotated[
        str | None,
        Query(description="Filter by drain type: primary | secondary | tertiary"),
    ] = None,
    top_n: Annotated[
        int,
        Query(ge=1, le=2000, description="Number of top-priority segments to return"),
    ] = 200,
) -> DrainPriorityResponse:
    """
    Rank storm-water drain segments by composite urgency score combining
    silt fraction, encroachment, culvert choke-points, and capacity deficit.
    """
    return risk_analysis_service.drain_priority_list(drain_type=drain_type, top_n=top_n)


@router.get(
    "/curve",
    response_model=RiskCurveResponse,
    summary="Flood risk vs. rainfall curve (P2)",
)
async def get_risk_curve(
    zone: Annotated[
        str | None,
        Query(description="Optional BBMP zone filter"),
    ] = None,
) -> RiskCurveResponse:
    """
    Sweep rainfall from 20 mm to 300 mm and return the number/percentage of
    flooded cells and people at risk city-wide and per zone.
    """
    return risk_analysis_service.risk_curve(zone=zone)


@router.get(
    "/equity",
    response_model=EquityResponse,
    summary="Compound equity & vulnerability index (P2)",
)
async def get_equity_vulnerability(
    rain_mm: Annotated[
        float,
        Query(ge=0.0, le=500.0, description="Rainfall scenario in mm"),
    ] = 100.0,
) -> EquityResponse:
    """
    Compute a compound vulnerability index combining flood probability (45%),
    distance to the nearest hospital (30%), and population density (25%).
    Highlights underserved high-risk communities.
    """
    return risk_analysis_service.equity_vulnerability_index(rain_mm=rain_mm)


@router.get(
    "/return-period",
    response_model=ReturnPeriodResponse,
    summary="Historical flood return period & annualised risk",
)
async def get_return_period(
    zone: Annotated[
        str | None,
        Query(description="Optional BBMP zone filter"),
    ] = None,
    top_n: Annotated[
        int,
        Query(ge=1, le=1000, description="Number of cells to return (sorted by shortest return period)"),
    ] = 100,
) -> ReturnPeriodResponse:
    """
    Estimate the flood return period (years between events) and expected
    flood days per year for each cell by blending 2015–2024 historical flood
    counts with the model's rainfall threshold exceedance probability.
    """
    return risk_analysis_service.return_period(zone=zone, top_n=top_n)


@router.get(
    "/hydrology-depth",
    summary="Probabilistic SCS-CN ponding depth & vehicle passability (Module A)",
)
async def get_hydrology_depth(
    lat: Annotated[float | None, Query(ge=-90, le=90, description="Optional point latitude")] = None,
    lon: Annotated[float | None, Query(ge=-180, le=180, description="Optional point longitude")] = None,
    rain_24h_mm: Annotated[float, Query(ge=0.0, le=500.0)] = 100.0,
    antecedent_3day_mm: Annotated[float, Query(ge=0.0, le=400.0)] = 35.0,
    vehicle_type: Annotated[str, Query(pattern="^(two_wheeler|car|suv|ambulance)$")] = "car",
    zone: Annotated[str | None, Query(description="Optional BBMP zone filter")] = None,
) -> dict:
    """
    Return Module A Log-Normal street ponding depth estimates and vehicle failure
    probabilities for a specific coordinate or city-wide grid summary.
    """
    from app.services.hydrology_service import hydrology_service

    if lat is not None and lon is not None:
        return hydrology_service.assess_point(
            lat=lat,
            lon=lon,
            rain_24h_mm=rain_24h_mm,
            antecedent_3day_mm=antecedent_3day_mm,
            vehicle_type=vehicle_type,
        )
    return hydrology_service.city_depth_summary(
        rain_24h_mm=rain_24h_mm,
        antecedent_3day_mm=antecedent_3day_mm,
        vehicle_type=vehicle_type,
        zone=zone,
    )
