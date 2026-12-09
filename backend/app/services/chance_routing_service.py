"""
Vehicle-Aware Chance-Constrained & CVaR Safe Routing Service (Module C)
─────────────────────────────────────────────────────────────────────────
Combines:
  - Module A (HydrologyService): SCS-CN + silted drainage Log-Normal street depth
  - Module B (FieldReportService): Bayesian-fused live field/citizen depth reports
  - Chance-Constrained Shortest Path: P_fail(p, v) = 1 - prod(1 - p_e(v)) <= alpha
  - Conditional Value-at-Risk (CVaR_0.95): tail-risk travel time minimization
    over spatially correlated Monte Carlo storm surge scenarios.
"""

from __future__ import annotations

import math
import time
from typing import Any

import networkx as nx
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.road_graph import graph_edge_geometry, road_graph_store, segment_id_for
from app.schemas.road_network import (
    BenchmarkCompareRequest,
    BenchmarkCompareResponse,
    BenchmarkMethodEntry,
    SafeRouteOption,
    SafeRouteRequest,
    SafeRouteResponse,
)
from app.services.graph_data_service import enrich_graph
from app.services.hydrology_service import VEHICLE_PROFILES, hydrology_service

MC_SCENARIOS = 100
LAGRANGIAN_LAMBDAS = [0.0, 40.0, 120.0, 350.0, 900.0, 2200.0, 5500.0, 14000.0]


def _is_elevated_edge(data: dict[str, Any]) -> bool:
    highway = str(data.get("highway", "")).lower()
    name = str(data.get("name", "")).lower()
    return (
        highway == "motorway"
        or data.get("bridge") in ("yes", True, 1)
        or "expressway" in name
        or "flyover" in name
        or "elevated" in name
    )


def _nearest_node(graph: nx.MultiDiGraph, lat: float, lon: float) -> Any:
    best_node = None
    best_dist = float("inf")
    for node_id, attrs in graph.nodes(data=True):
        nx_lon = attrs.get("x")
        nx_lat = attrs.get("y")
        if nx_lon is None or nx_lat is None:
            continue
        d = (float(nx_lat) - lat) ** 2 + (float(nx_lon) - lon) ** 2
        if d < best_dist:
            best_dist = d
            best_node = node_id
    return best_node


def _best_edge_data(
    graph: nx.MultiDiGraph, u: Any, v: Any, attr: str
) -> dict[str, Any]:
    edges = graph.get_edge_data(u, v) or {}
    return min(
        edges.values(),
        key=lambda d: float(d.get(attr, d.get("travel_time", 1e9)) or 1e9),
    )


class ChanceRoutingService:
    """Computes vehicle-specific chance-constrained & CVaR-optimal flood routes."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _prepare_enriched_graph(
        self,
        vehicle_type: str,
        rain_24h_mm: float,
        antecedent_3day_mm: float,
        bayesian_fusion: bool,
    ) -> nx.MultiDiGraph:
        raw_graph = await road_graph_store.get_graph()
        if raw_graph.number_of_nodes() == 0:
            from app.core.bengaluru_network import create_default_bengaluru_graph

            raw_graph = create_default_bengaluru_graph()

        graph = await enrich_graph(raw_graph, self.db)
        working = graph.copy()

        v_profile = VEHICLE_PROFILES.get(vehicle_type, VEHICLE_PROFILES["car"])
        speed_scale = float(v_profile["base_speed_factor"])

        # Cache per (rounded lat/lon cell + elevated flag) for sub-5ms scoring
        point_cache: dict[tuple[float, float, bool], dict[str, Any]] = {}

        for u, v, key, data in working.edges(keys=True, data=True):
            u_attrs = working.nodes[u]
            v_attrs = working.nodes[v]
            mid_lat = (float(u_attrs.get("y", 12.97)) + float(v_attrs.get("y", 12.97))) / 2.0
            mid_lon = (float(u_attrs.get("x", 77.59)) + float(v_attrs.get("x", 77.59))) / 2.0
            elevated = _is_elevated_edge(data)

            cache_key = (round(mid_lat, 3), round(mid_lon, 3), elevated)
            if cache_key not in point_cache:
                point_cache[cache_key] = hydrology_service.assess_point(
                    lat=mid_lat,
                    lon=mid_lon,
                    rain_24h_mm=rain_24h_mm,
                    antecedent_3day_mm=antecedent_3day_mm,
                    vehicle_type=vehicle_type,
                    bayesian_fusion=bayesian_fusion,
                    is_elevated=elevated,
                )

            assess = point_cache[cache_key]
            p_fail = float(assess.get("selected_vehicle_fail_prob", 0.0))
            q_op = max(1e-6, 1.0 - p_fail)
            log_risk = -math.log(q_op)

            base_tt = float(data.get("travel_time", 0.0) or 0.0)
            length_m = float(data.get("length", 1000.0) or 1000.0)
            if base_tt <= 0.0:
                base_tt = length_m / 8.33
            adj_tt = base_tt / max(speed_scale, 0.5)

            mean_depth_cm = float(assess.get("fused_mean_depth_cm", 1.0))
            std_depth_cm = float(assess.get("std_depth_cm", 0.3))
            p95_depth_cm = float(assess.get("p95_depth_cm", 1.5))

            cv = std_depth_cm / max(mean_depth_cm, 0.25)
            sigma_ln = math.sqrt(math.log(1.0 + cv * cv))
            mu_ln = math.log(max(mean_depth_cm, 0.25)) - 0.5 * sigma_ln * sigma_ln

            data["base_vehicle_tt"] = adj_tt
            data["p_fail"] = p_fail
            data["log_risk"] = log_risk
            data["mean_depth_cm"] = mean_depth_cm
            data["p95_depth_cm"] = p95_depth_cm
            data["mu_ln"] = mu_ln
            data["sigma_ln"] = sigma_ln
            data["cell_id"] = assess.get("cell_id", "N/A")
            data["bayesian_credibility"] = assess.get("bayesian_credibility", 0.0)
            data["is_elevated"] = elevated

        return working

    def _collect_candidate_paths(
        self,
        graph: nx.MultiDiGraph,
        origin_node: Any,
        dest_node: Any,
    ) -> list[list[Any]]:
        """Generate candidate simple paths via Lagrangian penalty sweep + risk-only path."""
        seen: set[tuple[Any, ...]] = set()
        paths: list[list[Any]] = []

        for lam in LAGRANGIAN_LAMBDAS:
            for _, _, _, data in graph.edges(keys=True, data=True):
                data["lagrangian_w"] = float(data["base_vehicle_tt"]) + lam * float(data["log_risk"])
            try:
                p = nx.shortest_path(graph, origin_node, dest_node, weight="lagrangian_w", method="dijkstra")
                t = tuple(p)
                if t not in seen:
                    seen.add(t)
                    paths.append(p)
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                pass

        # Pure minimum failure-risk path
        try:
            p_safe = nx.shortest_path(graph, origin_node, dest_node, weight="log_risk", method="dijkstra")
            t_safe = tuple(p_safe)
            if t_safe not in seen:
                seen.add(t_safe)
                paths.append(p_safe)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            pass

        return paths

    def _evaluate_path_stochastic(
        self,
        graph: nx.MultiDiGraph,
        path: list[Any],
        safe_depth_cm: float,
        max_failure_prob: float,
        cvar_weight: float,
    ) -> dict[str, Any]:
        """Evaluate path over M=100 correlated storm scenarios for E[T], VaR_95, CVaR_95, P_fail."""
        rng = np.random.default_rng(42)
        z_city = rng.normal(0.0, 1.0, size=MC_SCENARIOS)

        coordinates: list[tuple[float, float]] = []
        edges_meta: list[dict[str, Any]] = []
        total_length_m = 0.0
        log_op_sum = 0.0
        max_exp_depth = 0.0
        max_p95_depth = 0.0

        scenario_times = np.zeros(MC_SCENARIOS, dtype=float)
        cell_noise_cache: dict[str, np.ndarray] = {}

        for u, v in zip(path, path[1:]):
            data = _best_edge_data(graph, u, v, "lagrangian_w")
            geom = graph_edge_geometry(graph, u, v, data)
            coords = [tuple(pt) for pt in geom["coordinates"]]
            if coordinates and coords and coordinates[-1] == coords[0]:
                coords = coords[1:]
            coordinates.extend(coords)

            length_m = float(data.get("length", 0.0) or 0.0)
            base_tt = float(data.get("base_vehicle_tt", 60.0))
            p_fail = float(data.get("p_fail", 0.0))
            log_risk = float(data.get("log_risk", 0.0))
            mean_d = float(data.get("mean_depth_cm", 1.0))
            p95_d = float(data.get("p95_depth_cm", 1.5))
            mu_ln = float(data.get("mu_ln", 0.0))
            sigma_ln = float(data.get("sigma_ln", 0.2))
            cid = str(data.get("cell_id", f"{u}-{v}"))

            total_length_m += length_m
            log_op_sum += log_risk
            max_exp_depth = max(max_exp_depth, mean_d)
            max_p95_depth = max(max_p95_depth, p95_d)

            if cid not in cell_noise_cache:
                cell_noise_cache[cid] = rng.normal(0.0, 1.0, size=MC_SCENARIOS)
            z_local = cell_noise_cache[cid]
            # Variance-preserving spatial correlation (rho = 0.50 with city storm surge)
            z_corr = 0.5 * z_city + 0.8660254 * z_local
            depths = np.exp(mu_ln + sigma_ln * z_corr)

            ratio = depths / max(safe_depth_cm, 1.0)
            edge_times = np.where(
                ratio <= 0.2,
                base_tt,
                np.where(
                    ratio <= 1.0,
                    base_tt / np.maximum(0.40, 1.0 - 0.60 * ((ratio - 0.2) / 0.8)),
                    base_tt * 3.5 + 900.0,
                ),
            )
            scenario_times += edge_times

            edges_meta.append(
                {
                    "segment_id": segment_id_for(u, v, 0, data),
                    "name": data.get("name"),
                    "road_class": data.get("highway"),
                    "length_m": round(length_m, 1),
                    "base_travel_time_s": round(base_tt, 1),
                    "mean_depth_cm": round(mean_d, 2),
                    "p95_depth_cm": round(p95_d, 2),
                    "failure_prob": round(p_fail, 4),
                    "is_elevated": bool(data.get("is_elevated", False)),
                    "bayesian_credibility": float(data.get("bayesian_credibility", 0.0)),
                }
            )

        route_fail_prob = 1.0 - math.exp(-log_op_sum)
        route_fail_prob = max(0.0, min(1.0, route_fail_prob))

        exp_time = float(np.mean(scenario_times))
        var_95 = float(np.percentile(scenario_times, 95))
        tail = scenario_times[scenario_times >= var_95]
        cvar_95 = float(np.mean(tail)) if len(tail) > 0 else var_95
        cvar_obj = (1.0 - cvar_weight) * exp_time + cvar_weight * cvar_95

        return {
            "geometry": {"type": "LineString", "coordinates": coordinates},
            "total_length_m": round(total_length_m, 1),
            "expected_travel_time_s": round(exp_time, 1),
            "cvar_95_travel_time_s": round(cvar_95, 1),
            "var_95_travel_time_s": round(var_95, 1),
            "cvar_objective_s": cvar_obj,
            "route_failure_prob": round(route_fail_prob, 4),
            "safety_confidence_pct": round((1.0 - route_fail_prob) * 100.0, 1),
            "satisfies_chance_constraint": route_fail_prob <= max_failure_prob,
            "max_expected_depth_cm": round(max_exp_depth, 2),
            "max_p95_depth_cm": round(max_p95_depth, 2),
            "node_count": len(path),
            "edges": edges_meta,
        }

    async def compute_safe_routes(
        self, req: SafeRouteRequest
    ) -> SafeRouteResponse | None:
        """Compute safest (chance-constrained), balanced (CVaR), and fastest routes."""
        graph = await self._prepare_enriched_graph(
            vehicle_type=req.vehicle_type,
            rain_24h_mm=req.rain_24h_mm,
            antecedent_3day_mm=req.antecedent_3day_mm,
            bayesian_fusion=req.bayesian_fusion,
        )
        origin_node = _nearest_node(graph, req.origin.lat, req.origin.lon)
        dest_node = _nearest_node(graph, req.destination.lat, req.destination.lon)
        if origin_node is None or dest_node is None:
            return None

        v_profile = VEHICLE_PROFILES.get(req.vehicle_type, VEHICLE_PROFILES["car"])
        safe_depth_cm = float(v_profile["safe_depth_cm"])

        candidates = self._collect_candidate_paths(graph, origin_node, dest_node)
        if not candidates:
            return None

        evaluated = [
            self._evaluate_path_stochastic(
                graph=graph,
                path=p,
                safe_depth_cm=safe_depth_cm,
                max_failure_prob=req.max_failure_prob,
                cvar_weight=req.cvar_weight,
            )
            for p in candidates
            if len(p) >= 2
        ]
        if not evaluated:
            return None

        # 1. Fastest (minimum expected time)
        fastest = min(evaluated, key=lambda e: e["expected_travel_time_s"])

        # 2. Safest (satisfies chance constraint P_fail <= alpha with lowest time, else min P_fail)
        feasible = [e for e in evaluated if e["satisfies_chance_constraint"]]
        if feasible:
            safest = min(feasible, key=lambda e: (e["expected_travel_time_s"], e["route_failure_prob"]))
        else:
            safest = min(evaluated, key=lambda e: (e["route_failure_prob"], e["expected_travel_time_s"]))

        # 3. Balanced (minimum CVaR composite objective)
        balanced = min(evaluated, key=lambda e: e["cvar_objective_s"])

        def _to_option(opt_type: str, label: str, ev: dict[str, Any]) -> SafeRouteOption:
            return SafeRouteOption(
                option_type=opt_type,  # type: ignore[arg-type]
                label=label,
                geometry=ev["geometry"],
                total_length_m=ev["total_length_m"],
                expected_travel_time_s=ev["expected_travel_time_s"],
                cvar_95_travel_time_s=ev["cvar_95_travel_time_s"],
                var_95_travel_time_s=ev["var_95_travel_time_s"],
                route_failure_prob=ev["route_failure_prob"],
                safety_confidence_pct=ev["safety_confidence_pct"],
                satisfies_chance_constraint=ev["satisfies_chance_constraint"],
                max_expected_depth_cm=ev["max_expected_depth_cm"],
                max_p95_depth_cm=ev["max_p95_depth_cm"],
                node_count=ev["node_count"],
                edges=ev["edges"],
            )

        options = [
            _to_option("safest", "Safest (Chance-Constrained)", safest),
            _to_option("balanced", "Balanced (CVaR Low-Delay)", balanced),
            _to_option("fastest", "Fastest (Baseline)", fastest),
        ]

        return SafeRouteResponse(
            vehicle_type=req.vehicle_type,
            vehicle_safe_depth_cm=safe_depth_cm,
            rain_24h_mm=req.rain_24h_mm,
            antecedent_3day_mm=req.antecedent_3day_mm,
            max_failure_prob_alpha=req.max_failure_prob,
            options=options,
            recommended_type="safest",
        )

    async def compare_methods(
        self, req: BenchmarkCompareRequest
    ) -> BenchmarkCompareResponse | None:
        """Benchmark Baseline Dijkstra vs Risk-Weighted vs Chance-Constrained vs NIRVANA CVaR."""
        v_profile = VEHICLE_PROFILES.get(req.vehicle_type, VEHICLE_PROFILES["car"])
        safe_depth_cm = float(v_profile["safe_depth_cm"])
        results: list[BenchmarkMethodEntry] = []

        for rain_mm in req.rain_scenarios_mm:
            graph = await self._prepare_enriched_graph(
                vehicle_type=req.vehicle_type,
                rain_24h_mm=rain_mm,
                antecedent_3day_mm=35.0,
                bayesian_fusion=True,
            )
            origin_node = _nearest_node(graph, req.origin.lat, req.origin.lon)
            dest_node = _nearest_node(graph, req.destination.lat, req.destination.lon)
            if origin_node is None or dest_node is None:
                return None

            # 1. Baseline Dijkstra (dry travel time only)
            t0 = time.perf_counter()
            for _, _, _, d in graph.edges(keys=True, data=True):
                d["lagrangian_w"] = float(d["base_vehicle_tt"])
            p_base = nx.shortest_path(graph, origin_node, dest_node, weight="lagrangian_w", method="dijkstra")
            rt_base = (time.perf_counter() - t0) * 1000.0
            ev_base = self._evaluate_path_stochastic(graph, p_base, safe_depth_cm, req.max_failure_prob, 0.35)

            # 2. Deterministic Risk-Weighted Dijkstra
            t0 = time.perf_counter()
            for _, _, _, d in graph.edges(keys=True, data=True):
                risk_score = float(d.get("flood_risk_score") or 0.0)
                d["lagrangian_w"] = float(d["base_vehicle_tt"]) * (1.0 + 3.0 * risk_score)
            p_det = nx.shortest_path(graph, origin_node, dest_node, weight="lagrangian_w", method="dijkstra")
            rt_det = (time.perf_counter() - t0) * 1000.0
            ev_det = self._evaluate_path_stochastic(graph, p_det, safe_depth_cm, req.max_failure_prob, 0.35)

            # 3. Proposed Chance-Constrained + CVaR + Bayesian (NIRVANA 2.0)
            t0 = time.perf_counter()
            cands = self._collect_candidate_paths(graph, origin_node, dest_node)
            evals = [
                self._evaluate_path_stochastic(graph, p, safe_depth_cm, req.max_failure_prob, 0.35)
                for p in cands
                if len(p) >= 2
            ]
            feasible = [e for e in evals if e["satisfies_chance_constraint"]]
            ev_cc = (
                min(feasible, key=lambda e: e["cvar_objective_s"])
                if feasible
                else min(evals, key=lambda e: (e["route_failure_prob"], e["cvar_objective_s"]))
            )
            rt_cc = (time.perf_counter() - t0) * 1000.0

            for label, ev, rt in [
                ("Baseline Dijkstra", ev_base, rt_base),
                ("Deterministic Risk-Weighted", ev_det, rt_det),
                ("NIRVANA 2.0 (Chance-Constrained + CVaR + Bayesian)", ev_cc, rt_cc),
            ]:
                results.append(
                    BenchmarkMethodEntry(
                        rain_24h_mm=rain_mm,
                        method=label,
                        total_length_m=ev["total_length_m"],
                        expected_time_min=round(ev["expected_travel_time_s"] / 60.0, 2),
                        cvar_95_time_min=round(ev["cvar_95_travel_time_s"] / 60.0, 2),
                        route_failure_prob_pct=round(ev["route_failure_prob"] * 100.0, 2),
                        satisfies_constraint=ev["satisfies_chance_constraint"],
                        runtime_ms=round(rt, 2),
                    )
                )

        return BenchmarkCompareResponse(
            vehicle_type=req.vehicle_type,
            vehicle_safe_depth_cm=safe_depth_cm,
            max_failure_prob_alpha=req.max_failure_prob,
            results=results,
        )

