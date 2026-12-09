"""
Reports & Export endpoints  (Section 4.10 of README)
──────────────────────────────────────────────────────
Allows users to export data and generate summaries.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.field_reports import (
    FieldFloodReportCreate,
    FieldFloodReportListResponse,
    FieldFloodReportRecord,
    FieldReportVerifyRequest,
)
from app.services.field_report_service import field_report_service
from app.services.reports_service import ReportsService

router = APIRouter()


@router.get(
    "/export/flood-locations",
    summary="Export flood locations as GeoJSON",
)
async def export_flood_locations(
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Download the flood-prone location dataset as a GeoJSON file."""
    service = ReportsService(db)
    return await service.export_geojson("flood_locations")


@router.get(
    "/export/road-risk-scores",
    summary="Export road risk scores as CSV",
)
async def export_road_risk_scores(
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Download road-segment risk scores as a CSV file."""
    service = ReportsService(db)
    return await service.export_csv("road_risk_scores")


@router.get(
    "/export/cell-risk-scores",
    summary="Export ML cell risk scores as CSV",
)
async def export_cell_risk_scores(
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Download ML 1km grid cell flood risk scores as a CSV file."""
    service = ReportsService(db)
    return await service.export_csv("susceptibility_cells")


@router.get(
    "/export/scenario/{scenario_id}",
    summary="Export scenario results as JSON",
)
async def export_scenario(
    scenario_id: str,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Download the results of a previously run simulation scenario as JSON."""
    service = ReportsService(db)
    try:
        return await service.export_scenario(scenario_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/export/layer/{layer_id}",
    summary="Export a map layer as GeoJSON",
)
async def export_layer(
    layer_id: str,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Download any supported map layer as GeoJSON."""
    service = ReportsService(db)
    try:
        return await service.export_geojson(layer_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/summary",
    summary="Generate a documented scenario summary as JSON",
)
async def export_summary(
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Download network metrics, scenario outputs, and documented assumptions."""
    service = ReportsService(db)
    return await service.export_summary()


@router.post(
    "/submit",
    response_model=FieldFloodReportRecord,
    summary="Submit a crowdsourced / field flood observation",
)
async def submit_field_report(
    body: FieldFloodReportCreate,
) -> FieldFloodReportRecord:
    """
    Ingest a field or citizen waterlogging report and cross-check it against
    the ML model's prediction and rainfall threshold at the nearest grid cell.
    """
    return field_report_service.submit_report(body)


@router.get(
    "/live",
    response_model=FieldFloodReportListResponse,
    summary="List submitted field flood observations",
)
async def list_field_reports(
    zone: Annotated[str | None, Query(description="Optional BBMP zone filter")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> FieldFloodReportListResponse:
    """
    Return submitted field flood observations along with the model agreement rate.
    """
    return field_report_service.list_reports(zone=zone, limit=limit)


@router.post(
    "/{report_id}/verify",
    response_model=FieldFloodReportRecord,
    summary="Confirm or dispute a field flood report (Bayesian credibility update)",
)
async def verify_field_report(
    report_id: str,
    body: FieldReportVerifyRequest,
) -> FieldFloodReportRecord:
    """Apply a community or field-team confirmation/dispute and update Beta-Binomial trust."""
    updated = field_report_service.verify_report(report_id, body)
    if updated is None:
        raise HTTPException(status_code=404, detail="Field report not found.")
    return updated


@router.get(
    "/export/thresholds",
    summary="Export per-cell rainfall thresholds as GeoJSON or CSV",
)
async def export_thresholds(
    format: Annotated[
        str,
        Query(pattern="^(geojson|csv)$", description="Export format: geojson | csv"),
    ] = "geojson",
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Download per-cell critical rainfall thresholds and capacity metrics."""
    service = ReportsService(db)
    return await service.export_thresholds(fmt=format)


@router.get(
    "/export/drain-priority",
    summary="Export prioritised drain maintenance list as CSV",
)
async def export_drain_priority(
    top_n: Annotated[int, Query(ge=1, le=5000)] = 500,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Download ranked storm-water drain segments for BBMP maintenance."""
    service = ReportsService(db)
    return await service.export_drain_priority(top_n=top_n)


@router.get(
    "/export/equity",
    summary="Export compound equity & vulnerability index as CSV",
)
async def export_equity(
    rain_mm: Annotated[float, Query(ge=0.0, le=500.0)] = 100.0,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Download top vulnerable cells combining flood risk, hospital access, and density."""
    service = ReportsService(db)
    return await service.export_equity(rain_mm=rain_mm)
