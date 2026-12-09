"""
Unit & Integration tests for NIRVANA 2.0 Mathematical Modules:
  - Module A: SCS-CN Runoff & Log-Normal Ponding Depth (HydrologyService)
  - Module B: Bayesian Report Credibility & Time Decay (FieldReportService)
  - Module C: Vehicle-Aware Chance-Constrained & CVaR Safe Routing (ChanceRoutingService)
"""

from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient

from app.core.bengaluru_network import create_default_bengaluru_graph
from app.core.road_graph import road_graph_store
from app.schemas.field_reports import FieldFloodReportCreate, FieldFloodReportRecord, FieldReportVerifyRequest
from app.services.field_report_service import compute_bayesian_credibility
from app.services.hydrology_service import (
    adjust_cn_amc,
    curve_number_ii,
    exceedance_probability,
    hydrology_service,
    lognormal_params,
    scs_runoff_mm,
)


# ── Module A Tests ────────────────────────────────────────────────────────────

def test_scs_cn_monotonicity_and_amc():
    cn_ii = curve_number_ii(impervious_frac=0.80, green_cover_frac=0.15)
    assert 45.0 <= cn_ii <= 98.0

    cn_dry = adjust_cn_amc(cn_ii, antecedent_3day_mm=15.0)
    cn_wet = adjust_cn_amc(cn_ii, antecedent_3day_mm=70.0)
    assert cn_dry < cn_ii < cn_wet

    q_50 = scs_runoff_mm(50.0, cn_wet)
    q_150 = scs_runoff_mm(150.0, cn_wet)
    assert q_150 > q_50 >= 0.0


def test_lognormal_vehicle_exceedance_monotonicity():
    mu_ln, sigma_ln, _, _ = lognormal_params(mean_cm=22.0, cv=0.35)
    p_bike = exceedance_probability(15.0, mu_ln, sigma_ln)
    p_car = exceedance_probability(25.0, mu_ln, sigma_ln)
    p_suv = exceedance_probability(40.0, mu_ln, sigma_ln)
    assert 0.0 <= p_suv < p_car < p_bike <= 1.0


@pytest.mark.asyncio
async def test_hydrology_depth_endpoint(client: AsyncClient):
    resp = await client.get(
        "/api/v1/risk/hydrology-depth?lat=12.9172&lon=77.6229&rain_24h_mm=150&vehicle_type=two_wheeler"
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["cell_id"].startswith("C")
    assert data["fused_mean_depth_cm"] > 0
    assert data["vehicle_failure_probs"]["two_wheeler"] >= data["vehicle_failure_probs"]["suv"]


# ── Module B Tests ────────────────────────────────────────────────────────────

def test_bayesian_credibility_and_time_decay():
    now = datetime.now(timezone.utc)
    fresh = FieldFloodReportRecord(
        report_id="r1",
        reported_at=now.isoformat(),
        lat=12.9172,
        lon=77.6229,
        depth_cm=38.0,
        rain_24h_mm=120.0,
        reporter_type="citizen",
        model_risk_score=0.8,
        model_risk_label="high",
        model_flood_predicted=1,
        model_agreement=True,
        upvotes=4,
        disputes=0,
    )
    stale = fresh.model_copy(update={"reported_at": (now - timedelta(hours=12)).isoformat()})
    disputed = fresh.model_copy(update={"upvotes": 1, "disputes": 5})

    c_fresh, w_fresh = compute_bayesian_credibility(fresh, now=now)
    c_stale, w_stale = compute_bayesian_credibility(stale, now=now)
    c_disp, _ = compute_bayesian_credibility(disputed, now=now)

    assert c_fresh > c_stale
    assert w_fresh > w_stale
    assert c_fresh > c_disp


@pytest.mark.asyncio
async def test_report_submit_and_verify_endpoint(client: AsyncClient):
    sub = await client.post(
        "/api/v1/reports/submit",
        json={
            "lat": 12.9172,
            "lon": 77.6229,
            "depth_cm": 35.0,
            "rain_24h_mm": 120.0,
            "reporter_type": "citizen",
            "notes": "Silk Board underpass waterlogged",
        },
    )
    assert sub.status_code == 200
    rec = sub.json()
    rid = rec["report_id"]
    c0 = rec["credibility_score"]

    ver = await client.post(
        f"/api/v1/reports/{rid}/verify",
        json={"action": "confirm", "verifier_type": "field_team"},
    )
    assert ver.status_code == 200
    assert ver.json()["credibility_score"] >= c0
    assert ver.json()["upvotes"] > rec["upvotes"]


# ── Module C Tests ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_safe_route_and_benchmark_endpoints(client: AsyncClient):
    # Use full 40-node Bengaluru baseline graph for realistic multi-path optimization
    await road_graph_store.replace_graph(create_default_bengaluru_graph())

    resp = await client.post(
        "/api/v1/network/safe-route",
        json={
            "origin": {"lat": 12.9150, "lon": 77.4850},
            "destination": {"lat": 12.9260, "lon": 77.6760},
            "vehicle_type": "two_wheeler",
            "rain_24h_mm": 150.0,
            "antecedent_3day_mm": 45.0,
            "max_failure_prob": 0.10,
            "cvar_weight": 0.35,
            "bayesian_fusion": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["vehicle_safe_depth_cm"] == 15.0
    assert len(data["options"]) == 3
    by_type = {o["option_type"]: o for o in data["options"]}
    assert by_type["safest"]["route_failure_prob"] <= by_type["fastest"]["route_failure_prob"] + 1e-6
    assert by_type["safest"]["cvar_95_travel_time_s"] >= by_type["safest"]["expected_travel_time_s"] - 1e-3

    bench = await client.post(
        "/api/v1/network/compare-methods",
        json={
            "origin": {"lat": 12.9150, "lon": 77.4850},
            "destination": {"lat": 12.9260, "lon": 77.6760},
            "vehicle_type": "car",
            "rain_scenarios_mm": [50.0, 150.0],
        },
    )
    assert bench.status_code == 200
    assert len(bench.json()["results"]) == 6

