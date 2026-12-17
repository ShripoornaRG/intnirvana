"""
Hydrology & Probabilistic Road Passability Service (Module A)
───────────────────────────────────────────────────────────
Integrates antecedent-adjusted SCS Curve Number (SCS-CN) rainfall-runoff
modelling with silted storm-water drain (SWD) capacity deficits, terrain
depression traps, and ML prediction uncertainty to model street-level water
depth as a calibrated Log-Normal probability distribution:

    D_e ~ LogNormal(mu_ln, sigma_ln)

From this distribution, the service computes exact vehicle-specific road
failure probabilities:

    P(D_e > D_safe(v)) = 1 - Phi((ln(D_safe(v)) - mu_ln) / sigma_ln)

Supports optional Bayesian fusion with live verified citizen/field depth
observations (Module B) when computing road-segment passability.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from app.services.ml_service import KM_PER_DEG_LAT, KM_PER_DEG_LON, MLService, ml_service

logger = logging.getLogger(__name__)

# Safe wading depth thresholds (cm) for Bengaluru vehicle classes
VEHICLE_PROFILES: dict[str, dict[str, Any]] = {
    "two_wheeler": {
        "label": "2-Wheeler",
        "safe_depth_cm": 15.0,
        "base_speed_factor": 0.90,
    },
    "car": {
        "label": "Car / Hatchback",
        "safe_depth_cm": 25.0,
        "base_speed_factor": 1.00,
    },
    "suv": {
        "label": "SUV",
        "safe_depth_cm": 40.0,
        "base_speed_factor": 0.98,
    },
    "ambulance": {
        "label": "Ambulance",
        "safe_depth_cm": 50.0,
        "base_speed_factor": 1.15,
    },
}


@dataclass(frozen=True)
class DepthDistribution:
    """Calibrated Log-Normal street ponding depth distribution."""

    cell_id: str
    zone: str
    scs_cn: float
    runoff_mm: float
    effective_drain_cap_mm_hr: float
    excess_runoff_mm: float
    prior_mean_depth_cm: float
    fused_mean_depth_cm: float
    std_depth_cm: float
    mu_ln: float
    sigma_ln: float
    p95_depth_cm: float
    ml_probability: float
    ml_confidence: float
    bayesian_credibility: float
    bayesian_report_count: int


def norm_cdf(z: float) -> float:
    """Standard normal cumulative distribution function Phi(z)."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def curve_number_ii(impervious_frac: float, green_cover_frac: float) -> float:
    """Estimate SCS AMC-II Curve Number from impervious & green-cover fractions."""
    cn = 55.0 + 43.0 * float(impervious_frac) - 10.0 * float(green_cover_frac)
    return max(45.0, min(98.0, cn))


def adjust_cn_amc(cn_ii: float, antecedent_3day_mm: float) -> float:
    """Adjust SCS Curve Number for Antecedent Moisture Condition (AMC-I/II/III)."""
    if antecedent_3day_mm < 35.0:
        # AMC-I (dry antecedent soil)
        return max(30.0, (4.2 * cn_ii) / (10.0 - 0.058 * cn_ii))
    if antecedent_3day_mm > 53.0:
        # AMC-III (saturated antecedent soil)
        return min(99.0, (23.0 * cn_ii) / (10.0 + 0.13 * cn_ii))
    return cn_ii


def scs_runoff_mm(rain_24h_mm: float, cn: float) -> float:
    """Compute SCS-CN direct surface runoff depth Q (mm)."""
    if rain_24h_mm <= 0.0 or cn <= 0.0:
        return 0.0
    s = (25400.0 / cn) - 254.0
    ia = 0.2 * s
    if rain_24h_mm <= ia:
        return 0.0
    return ((rain_24h_mm - ia) ** 2) / (rain_24h_mm + 0.8 * s)


def lognormal_params(mean_cm: float, cv: float) -> tuple[float, float, float, float]:
    """Convert (mean, coefficient of variation) -> (mu_ln, sigma_ln, std_cm, p95_cm)."""
    safe_mean = max(mean_cm, 0.25)
    safe_cv = max(0.10, min(cv, 1.50))
    sigma_ln_sq = math.log(1.0 + safe_cv * safe_cv)
    sigma_ln = math.sqrt(sigma_ln_sq)
    mu_ln = math.log(safe_mean) - 0.5 * sigma_ln_sq
    std_cm = safe_mean * safe_cv
    p95_cm = math.exp(mu_ln + 1.6448536 * sigma_ln)
    return mu_ln, sigma_ln, std_cm, p95_cm


def exceedance_probability(depth_threshold_cm: float, mu_ln: float, sigma_ln: float) -> float:
    """Return exact P(D_e > depth_threshold_cm) under LogNormal(mu_ln, sigma_ln)."""
    if depth_threshold_cm <= 0.0:
        return 1.0
    if sigma_ln <= 1e-6:
        return 1.0 if math.exp(mu_ln) > depth_threshold_cm else 0.0
    z = (math.log(depth_threshold_cm) - mu_ln) / sigma_ln
    prob = 1.0 - norm_cdf(z)
    return max(0.0, min(1.0, prob))


class HydrologyService:
    """Computes probabilistic street ponding depth & vehicle passability across Bengaluru."""

    def __init__(self) -> None:
        self.ml: MLService = ml_service

    def _ml_cell_scores_map(self, rain_24h_mm: float) -> dict[str, tuple[float, float]]:
        """Return {cell_id: (flood_probability, confidence_score)} interpolated for rain_24h_mm."""
        scores = self.ml.scores_df
        if scores.empty or "cell_id" not in scores.columns:
            return {}

        if "scenario_rain_24h_mm" not in scores.columns:
            return {
                str(r["cell_id"]): (
                    float(r.get("flood_probability", 0.2)),
                    float(r.get("confidence_score", 0.8)),
                )
                for _, r in scores.iterrows()
            }

        piv_prob = scores.pivot_table(
            index="cell_id",
            columns="scenario_rain_24h_mm",
            values="flood_probability",
            aggfunc="first",
        )
        piv_conf = scores.pivot_table(
            index="cell_id",
            columns="scenario_rain_24h_mm",
            values="confidence_score",
            aggfunc="first",
        )
        avail = sorted([float(c) for c in piv_prob.columns if isinstance(c, (int, float))])
        if not avail:
            return {}

        if rain_24h_mm <= avail[0]:
            probs = piv_prob[avail[0]] * (rain_24h_mm / max(avail[0], 1.0))
            confs = piv_conf[avail[0]]
        elif rain_24h_mm >= avail[-1]:
            extra = (rain_24h_mm - avail[-1]) / 100.0 * 0.15
            probs = (piv_prob[avail[-1]] + extra).clip(upper=1.0)
            confs = piv_conf[avail[-1]]
        else:
            lo = max(r for r in avail if r <= rain_24h_mm)
            hi = min(r for r in avail if r >= rain_24h_mm)
            w = 0.0 if hi == lo else (rain_24h_mm - lo) / (hi - lo)
            probs = piv_prob[lo] * (1.0 - w) + piv_prob[hi] * w
            confs = piv_conf[lo] * (1.0 - w) + piv_conf[hi] * w

        out: dict[str, tuple[float, float]] = {}
        for cid in probs.index:
            p_val = float(probs.loc[cid]) if pd.notna(probs.loc[cid]) else 0.15
            c_val = float(confs.loc[cid]) if cid in confs.index and pd.notna(confs.loc[cid]) else 0.80
            out[str(cid)] = (max(0.0, min(1.0, p_val)), max(0.25, min(0.99, c_val)))
        return out

    def _nearest_cell_row(self, lat: float, lon: float) -> pd.Series | None:
        """Vectorized nearest-cell lookup matching ml_service projection."""
        grid = self.ml.grid_df
        if grid.empty:
            return None
        dlat = (grid["lat"].to_numpy(dtype=float) - lat) * KM_PER_DEG_LAT
        dlon = (grid["lon"].to_numpy(dtype=float) - lon) * KM_PER_DEG_LON
        idx = int(np.argmin(dlat * dlat + dlon * dlon))
        return grid.iloc[idx]

    def estimate_cell_depth(
        self,
        row: pd.Series,
        rain_24h_mm: float = 100.0,
        antecedent_3day_mm: float = 35.0,
        peak_fraction: float = 0.40,
        ml_prob: float | None = None,
        ml_conf: float | None = None,
        bayesian_fusion: bool = True,
        elevation_multiplier: float = 1.0,
    ) -> DepthDistribution:
        """Compute Log-Normal street ponding depth distribution for one grid cell."""
        cid = str(row["cell_id"])
        zone = str(row.get("zone", "Central"))

        imperv = float(row.get("impervious_frac", 0.65))
        green = float(row.get("green_cover_frac", 0.25))
        drain_cap = float(row.get("drain_capacity_mm_hr", 12.0))
        silt = float(row.get("drain_silt_index", 0.30))
        encroached = float(row.get("drain_encroached_frac", 0.25))
        low_lying_m = float(row.get("low_lying_m", 3.0))
        slope_pct = float(row.get("slope_pct", 1.0))
        chokes = float(row.get("culvert_choke_points", 0.0))

        # 1. Antecedent-adjusted SCS-CN runoff
        cn_ii = curve_number_ii(imperv, green)
        cn = adjust_cn_amc(cn_ii, antecedent_3day_mm)
        runoff_q = scs_runoff_mm(rain_24h_mm, cn)

        # 2. Silted + encroached drainage deficit during storm peak
        eff_cap = max(1.5, drain_cap * (1.0 - 0.45 * silt) * (1.0 - 0.25 * encroached))
        peak_hours = max(1.0, 3.0 * (peak_fraction / 0.40))
        peak_runoff_mm = runoff_q * peak_fraction
        drain_handled_mm = eff_cap * peak_hours
        excess_mm = max(0.0, peak_runoff_mm - drain_handled_mm)

        if ml_prob is None or ml_conf is None:
            pred = self.ml.predict_location(
                lat=float(row["lat"]),
                lon=float(row["lon"]),
                rain_24h_mm=rain_24h_mm,
            )
            ml_prob = float(pred.get("risk_score", 0.2)) if ml_prob is None else ml_prob
            ml_conf = float(pred.get("confidence_score", 0.8)) if ml_conf is None else ml_conf

        # 3. Street micro-depression ponding depth (cm)
        # Excess sheet runoff concentrates in low-lying corridors and gentle-slope traps
        trap_factor = 1.0 + 0.14 * min(max(low_lying_m, 0.0), 15.0) + 0.35 / max(slope_pct, 0.35)
        ml_amp = 0.55 + 1.45 * ml_prob
        prior_depth_cm = ((excess_mm / 10.0) * trap_factor * ml_amp + ml_prob * 6.0) * elevation_multiplier
        prior_depth_cm = round(max(0.25, prior_depth_cm), 2)

        # 4. Optional Bayesian fusion with live field / citizen observations (Module B)
        fused_depth_cm = prior_depth_cm
        credibility = 0.0
        report_count = 0
        if bayesian_fusion:
            from app.services.field_report_service import field_report_service

            fused_depth_cm, credibility, report_count = field_report_service.fuse_cell_depth(
                cell_id=cid,
                prior_depth_cm=prior_depth_cm,
            )

        # 5. Calibrated Log-Normal dispersion (higher uncertainty at low confidence / choke points)
        cv = 0.22 + 0.38 * (1.0 - ml_conf) + 0.04 * min(chokes, 5.0)
        if report_count > 0 and credibility >= 0.45:
            # Verified live observations sharpen uncertainty
            cv *= max(0.65, 1.0 - 0.30 * credibility)

        mu_ln, sigma_ln, std_cm, p95_cm = lognormal_params(fused_depth_cm, cv)

        return DepthDistribution(
            cell_id=cid,
            zone=zone,
            scs_cn=round(cn, 2),
            runoff_mm=round(runoff_q, 2),
            effective_drain_cap_mm_hr=round(eff_cap, 2),
            excess_runoff_mm=round(excess_mm, 2),
            prior_mean_depth_cm=round(prior_depth_cm, 2),
            fused_mean_depth_cm=round(fused_depth_cm, 2),
            std_depth_cm=round(std_cm, 2),
            mu_ln=round(mu_ln, 4),
            sigma_ln=round(sigma_ln, 4),
            p95_depth_cm=round(p95_cm, 2),
            ml_probability=round(ml_prob, 4),
            ml_confidence=round(ml_conf, 3),
            bayesian_credibility=round(credibility, 3),
            bayesian_report_count=report_count,
        )

    def assess_point(
        self,
        lat: float,
        lon: float,
        rain_24h_mm: float = 100.0,
        antecedent_3day_mm: float = 35.0,
        vehicle_type: str = "car",
        bayesian_fusion: bool = True,
        is_elevated: bool = False,
    ) -> dict[str, Any]:
        """Estimate water depth distribution & failure probabilities at a GPS coordinate."""
        row = self._nearest_cell_row(lat, lon)
        if row is None:
            mu_ln, sigma_ln, std_cm, p95_cm = lognormal_params(1.0, 0.3)
            return {
                "lat": lat,
                "lon": lon,
                "cell_id": "N/A",
                "zone": "Unknown",
                "prior_mean_depth_cm": 1.0,
                "fused_mean_depth_cm": 1.0,
                "std_depth_cm": round(std_cm, 2),
                "p95_depth_cm": round(p95_cm, 2),
                "scs_cn": 80.0,
                "runoff_mm": 0.0,
                "effective_drain_cap_mm_hr": 10.0,
                "vehicle_failure_probs": {
                    k: round(exceedance_probability(v["safe_depth_cm"], mu_ln, sigma_ln), 4)
                    for k, v in VEHICLE_PROFILES.items()
                },
                "selected_vehicle": vehicle_type,
                "selected_vehicle_fail_prob": 0.0,
            }

        ml_map = self._ml_cell_scores_map(rain_24h_mm)
        cid = str(row["cell_id"])
        ml_prob, ml_conf = ml_map.get(cid, (None, None))
        elev_mult = 0.35 if is_elevated else 1.0

        dist = self.estimate_cell_depth(
            row=row,
            rain_24h_mm=rain_24h_mm,
            antecedent_3day_mm=antecedent_3day_mm,
            ml_prob=ml_prob,
            ml_conf=ml_conf,
            bayesian_fusion=bayesian_fusion,
            elevation_multiplier=elev_mult,
        )

        v_probs = {
            k: round(exceedance_probability(v["safe_depth_cm"], dist.mu_ln, dist.sigma_ln), 4)
            for k, v in VEHICLE_PROFILES.items()
        }
        v_key = vehicle_type if vehicle_type in VEHICLE_PROFILES else "car"

        return {
            "lat": lat,
            "lon": lon,
            "cell_id": dist.cell_id,
            "zone": dist.zone,
            "scs_cn": dist.scs_cn,
            "runoff_mm": dist.runoff_mm,
            "effective_drain_cap_mm_hr": dist.effective_drain_cap_mm_hr,
            "excess_runoff_mm": dist.excess_runoff_mm,
            "prior_mean_depth_cm": dist.prior_mean_depth_cm,
            "fused_mean_depth_cm": dist.fused_mean_depth_cm,
            "std_depth_cm": dist.std_depth_cm,
            "p95_depth_cm": dist.p95_depth_cm,
            "ml_probability": dist.ml_probability,
            "ml_confidence": dist.ml_confidence,
            "bayesian_credibility": dist.bayesian_credibility,
            "bayesian_report_count": dist.bayesian_report_count,
            "vehicle_failure_probs": v_probs,
            "selected_vehicle": v_key,
            "selected_vehicle_fail_prob": v_probs[v_key],
        }

    def city_depth_summary(
        self,
        rain_24h_mm: float = 100.0,
        antecedent_3day_mm: float = 35.0,
        vehicle_type: str = "car",
        zone: str | None = None,
        bayesian_fusion: bool = True,
    ) -> dict[str, Any]:
        """Compute street-depth & vehicle impassability stats across all 881 cells."""
        grid = self.ml.grid_df
        if grid.empty:
            return {"total_cells": 0, "cells": []}

        v_key = vehicle_type if vehicle_type in VEHICLE_PROFILES else "car"
        safe_cm = float(VEHICLE_PROFILES[v_key]["safe_depth_cm"])
        ml_map = self._ml_cell_scores_map(rain_24h_mm)

        subset = grid[grid["zone"] == zone] if zone else grid
        cells_out: list[dict[str, Any]] = []
        depths: list[float] = []
        fail_probs: list[float] = []
        unsafe_count = 0

        for _, row in subset.iterrows():
            cid = str(row["cell_id"])
            ml_prob, ml_conf = ml_map.get(cid, (None, None))
            dist = self.estimate_cell_depth(
                row=row,
                rain_24h_mm=rain_24h_mm,
                antecedent_3day_mm=antecedent_3day_mm,
                ml_prob=ml_prob,
                ml_conf=ml_conf,
                bayesian_fusion=bayesian_fusion,
            )
            p_fail = exceedance_probability(safe_cm, dist.mu_ln, dist.sigma_ln)
            depths.append(dist.fused_mean_depth_cm)
            fail_probs.append(p_fail)
            if dist.fused_mean_depth_cm >= safe_cm:
                unsafe_count += 1

            cells_out.append(
                {
                    "cell_id": cid,
                    "lat": round(float(row["lat"]), 5),
                    "lon": round(float(row["lon"]), 5),
                    "zone": dist.zone,
                    "scs_cn": dist.scs_cn,
                    "runoff_mm": dist.runoff_mm,
                    "fused_mean_depth_cm": dist.fused_mean_depth_cm,
                    "p95_depth_cm": dist.p95_depth_cm,
                    "fail_prob": round(p_fail, 4),
                    "bayesian_credibility": dist.bayesian_credibility,
                }
            )

        cells_out.sort(key=lambda c: c["fused_mean_depth_cm"], reverse=True)
        n = len(cells_out)
        return {
            "rain_24h_mm": rain_24h_mm,
            "antecedent_3day_mm": antecedent_3day_mm,
            "vehicle_type": v_key,
            "vehicle_safe_depth_cm": safe_cm,
            "total_cells": n,
            "unsafe_cells_count": unsafe_count,
            "unsafe_cells_pct": round(100.0 * unsafe_count / max(n, 1), 1),
            "mean_depth_cm": round(float(np.mean(depths)), 2) if depths else 0.0,
            "max_depth_cm": round(float(np.max(depths)), 2) if depths else 0.0,
            "mean_fail_prob": round(float(np.mean(fail_probs)), 4) if fail_probs else 0.0,
            "top_cells": cells_out[:30],
            "cells": cells_out,
        }


hydrology_service = HydrologyService()

