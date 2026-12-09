"""
Pydantic schemas for Road-Network API.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Graph summary
# ---------------------------------------------------------------------------


class GraphSummaryResponse(BaseModel):
    node_count: int
    edge_count: int
    connected_components: int
    largest_component_nodes: int
    total_road_length_km: float
    average_node_degree: float
    crs: str = Field("EPSG:4326", description="Coordinate reference system")


class GraphBuildRequest(BaseModel):
    bbox: tuple[float, float, float, float] | None = Field(
        None,
        description="Optional bbox: lat_min,lon_min,lat_max,lon_max; defaults to study area.",
    )

    @field_validator("bbox")
    @classmethod
    def validate_bbox(
        cls, value: tuple[float, float, float, float] | None
    ) -> tuple[float, float, float, float] | None:
        if value is None:
            return value
        lat_min, lon_min, lat_max, lon_max = value
        if not (
            -90 <= lat_min < lat_max <= 90
            and -180 <= lon_min < lon_max <= 180
            and lat_max - lat_min <= 0.5
            and lon_max - lon_min <= 0.5
        ):
            raise ValueError("bbox must be ordered and cover no more than 0.5 degrees per side.")
        return value


# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------


class LatLon(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)


class RouteRequest(BaseModel):
    origin: LatLon
    destination: LatLon
    weight: Literal["length", "travel_time"] = "travel_time"
    scenario: Literal[
        "normal",
        "mild",
        "moderate",
        "severe",
        "rain_50",
        "rain_100",
        "rain_150",
        "rain_200",
    ] = "normal"


class RouteResponse(BaseModel):
    geometry: dict[str, Any]  # GeoJSON LineString
    total_length_m: float
    total_travel_time_s: float
    node_count: int
    edges: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Edge details (segment id, length, road class, …)",
    )


# ---------------------------------------------------------------------------
# Road segments
# ---------------------------------------------------------------------------


class RoadSegmentResponse(BaseModel):
    id: int
    osm_id: str | None = None
    name: str | None = None
    road_class: str | None = None
    length_m: float
    travel_time_s: float
    flood_risk_score: float | None = Field(None, ge=0.0, le=1.0)
    centrality_score: float | None = None
    geometry: dict[str, Any]  # GeoJSON LineString


# ---------------------------------------------------------------------------
# Critical roads
# ---------------------------------------------------------------------------


class CriticalRoadEntry(BaseModel):
    rank: int
    segment_id: int
    name: str | None
    composite_score: float
    flood_risk_score: float | None
    centrality_score: float
    affected_origins: int | None
    hospital_impact: float | None
    geometry: dict[str, Any]


class CriticalRoadsResponse(BaseModel):
    roads: list[CriticalRoadEntry]
    ranking_factors: list[str] = Field(
        default=["flood_susceptibility", "betweenness_centrality"]
    )


# ---------------------------------------------------------------------------
# Module C: Vehicle-Aware Chance-Constrained & CVaR Safe Routing
# ---------------------------------------------------------------------------


class SafeRouteRequest(BaseModel):
    origin: LatLon
    destination: LatLon
    vehicle_type: Literal["two_wheeler", "car", "suv", "ambulance"] = "car"
    rain_24h_mm: float = Field(100.0, ge=0.0, le=500.0)
    antecedent_3day_mm: float = Field(35.0, ge=0.0, le=400.0)
    max_failure_prob: float = Field(
        0.05, ge=0.001, le=0.5, description="Chance constraint alpha: max allowed route failure probability"
    )
    cvar_weight: float = Field(
        0.35, ge=0.0, le=1.0, description="Gamma weight on CVaR-95 tail risk vs expected time"
    )
    bayesian_fusion: bool = Field(
        True, description="Fuse Module B verified citizen/field depth reports into passability"
    )


class SafeRouteOption(BaseModel):
    option_type: Literal["safest", "balanced", "fastest"]
    label: str
    geometry: dict[str, Any]
    total_length_m: float
    expected_travel_time_s: float
    cvar_95_travel_time_s: float
    var_95_travel_time_s: float
    route_failure_prob: float
    safety_confidence_pct: float
    satisfies_chance_constraint: bool
    max_expected_depth_cm: float
    max_p95_depth_cm: float
    node_count: int
    edges: list[dict[str, Any]] = Field(default_factory=list)


class SafeRouteResponse(BaseModel):
    vehicle_type: str
    vehicle_safe_depth_cm: float
    rain_24h_mm: float
    antecedent_3day_mm: float
    max_failure_prob_alpha: float
    options: list[SafeRouteOption]
    recommended_type: Literal["safest", "balanced", "fastest"]


class BenchmarkMethodEntry(BaseModel):
    rain_24h_mm: float
    method: str
    total_length_m: float
    expected_time_min: float
    cvar_95_time_min: float
    route_failure_prob_pct: float
    satisfies_constraint: bool
    runtime_ms: float


class BenchmarkCompareRequest(BaseModel):
    origin: LatLon
    destination: LatLon
    vehicle_type: Literal["two_wheeler", "car", "suv", "ambulance"] = "car"
    rain_scenarios_mm: list[float] = Field(default=[50.0, 100.0, 150.0, 200.0])
    max_failure_prob: float = Field(0.05, ge=0.001, le=0.5)


class BenchmarkCompareResponse(BaseModel):
    vehicle_type: str
    vehicle_safe_depth_cm: float
    max_failure_prob_alpha: float
    results: list[BenchmarkMethodEntry]
