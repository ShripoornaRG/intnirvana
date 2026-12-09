"""
Field Flood Report & Bayesian Verification Service (Module B)
─────────────────────────────────────────────────────────────
Ingests crowdsourced / field-team waterlogging observations, cross-checks each
report against the ML model's prediction and threshold at that cell, computes
Beta-Binomial credibility with exponential half-life decay, and fuses verified
observations with Module A's hydrological prior depth.
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import math
from pathlib import Path
import uuid

from app.core.config import settings
from app.schemas.field_reports import (
    FieldFloodReportCreate,
    FieldFloodReportListResponse,
    FieldFloodReportRecord,
    FieldReportVerifyRequest,
)
from app.services.ml_service import ml_service
from app.services.threshold_service import threshold_service

logger = logging.getLogger(__name__)

# Half-life for flood report relevance (4 hours)
REPORT_HALF_LIFE_HOURS = 4.0
DECAY_LAMBDA = math.log(2.0) / REPORT_HALF_LIFE_HOURS

REPORTER_WEIGHTS: dict[str, float] = {
    "sensor": 3.5,
    "field_team": 3.0,
    "traffic_police": 2.8,
    "citizen": 1.0,
}


def _parse_iso(ts: str) -> datetime:
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return datetime.now(timezone.utc)


def compute_bayesian_credibility(
    record: FieldFloodReportRecord,
    now: datetime | None = None,
) -> tuple[float, float]:
    """
    Compute time-decayed Beta-Binomial credibility E[theta | t] and effective weight.

        alpha(t) = alpha_0 + (w_init + w_confirm) * exp(-lambda * dt_hr)
        beta(t)  = beta_0  + w_dispute * exp(-lambda * dt_hr)
        c(t)     = alpha(t) / (alpha(t) + beta(t))
    """
    ref_time = now or datetime.now(timezone.utc)
    dt_hours = max(0.0, (ref_time - _parse_iso(record.reported_at)).total_seconds() / 3600.0)
    decay = math.exp(-DECAY_LAMBDA * dt_hours)

    w_rep = REPORTER_WEIGHTS.get(record.reporter_type.lower(), 1.0)
    alpha_0 = 1.5 + (0.6 if record.model_agreement else 0.0)
    beta_0 = 1.5 + (0.3 if not record.model_agreement else 0.0)

    confirm_evidence = max(0, record.upvotes - 1) * 1.0 + w_rep
    dispute_evidence = max(0, record.disputes) * 1.2

    alpha_t = alpha_0 + confirm_evidence * decay
    beta_t = beta_0 + dispute_evidence * decay

    credibility = alpha_t / max(alpha_t + beta_t, 1e-6)
    effective_weight = (confirm_evidence + 0.5) * decay * credibility
    return round(credibility, 3), round(effective_weight, 3)


class FieldReportService:
    """Service for storing, Bayesian-scoring, and fusing field flood reports."""

    def __init__(self) -> None:
        self._store_path = Path(settings.CACHE_DIR) / "field_flood_reports.jsonl"
        self._records: list[FieldFloodReportRecord] | None = None

    def _load(self) -> list[FieldFloodReportRecord]:
        if self._records is not None:
            return self._records
        loaded: list[FieldFloodReportRecord] = []
        if self._store_path.is_file():
            try:
                with open(self._store_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line:
                            loaded.append(FieldFloodReportRecord.model_validate_json(line))
            except Exception as exc:
                logger.warning("Failed to load field flood reports (%s)", exc)
        self._records = loaded
        return self._records

    def _rewrite_store(self, records: list[FieldFloodReportRecord]) -> None:
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._store_path, "w", encoding="utf-8") as f:
                for rec in reversed(records):
                    f.write(rec.model_dump_json() + "\n")
        except Exception as exc:
            logger.warning("Could not rewrite field flood reports (%s)", exc)

    def _refresh_record(
        self,
        rec: FieldFloodReportRecord,
        now: datetime | None = None,
    ) -> FieldFloodReportRecord:
        cred, weight = compute_bayesian_credibility(rec, now=now)
        return rec.model_copy(
            update={"credibility_score": cred, "effective_weight": weight}
        )

    def submit_report(self, payload: FieldFloodReportCreate) -> FieldFloodReportRecord:
        records = self._load()

        pred = ml_service.predict_location(
            lat=payload.lat,
            lon=payload.lon,
            rain_24h_mm=payload.rain_24h_mm,
        )
        cid = pred.get("nearest_cell_id")

        thresh_mm: float | None = None
        if cid:
            t_df = threshold_service._compute_all_thresholds_df()
            if not t_df.empty:
                m = t_df[t_df["cell_id"] == cid]
                if not m.empty:
                    thresh_mm = round(float(m.iloc[0]["threshold_rain_mm"]), 1)

        observed_flood = 1 if payload.depth_cm >= 15.0 else 0
        predicted_flood = int(pred.get("flood_predicted", 0))
        agreement = observed_flood == predicted_flood

        record = FieldFloodReportRecord(
            report_id=str(uuid.uuid4())[:8],
            reported_at=datetime.now(timezone.utc).isoformat(),
            lat=payload.lat,
            lon=payload.lon,
            depth_cm=payload.depth_cm,
            rain_24h_mm=payload.rain_24h_mm,
            reporter_type=payload.reporter_type,
            notes=payload.notes,
            photo_url=payload.photo_url,
            nearest_cell_id=cid,
            zone=pred.get("zone"),
            model_risk_score=float(pred.get("risk_score", 0.0)),
            model_risk_label=str(pred.get("risk_label", "low")),
            model_flood_predicted=predicted_flood,
            threshold_rain_mm=thresh_mm,
            model_agreement=agreement,
            upvotes=1,
            disputes=0,
        )
        record = self._refresh_record(record)

        records.insert(0, record)
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._store_path, "a", encoding="utf-8") as f:
                f.write(record.model_dump_json() + "\n")
        except Exception as exc:
            logger.warning("Could not persist field flood report (%s)", exc)

        return record

    def verify_report(
        self,
        report_id: str,
        payload: FieldReportVerifyRequest,
    ) -> FieldFloodReportRecord | None:
        """Apply a confirm or dispute vote and recalculate Bayesian credibility."""
        records = self._load()
        boost = 2 if payload.verifier_type in ("field_team", "sensor", "traffic_police") else 1
        for idx, rec in enumerate(records):
            if rec.report_id == report_id:
                updated = rec.model_copy(
                    update={
                        "upvotes": rec.upvotes + boost if payload.action == "confirm" else rec.upvotes,
                        "disputes": rec.disputes + boost if payload.action == "dispute" else rec.disputes,
                    }
                )
                updated = self._refresh_record(updated)
                records[idx] = updated
                self._rewrite_store(records)
                return updated
        return None

    def list_reports(
        self,
        zone: str | None = None,
        limit: int = 100,
    ) -> FieldFloodReportListResponse:
        now = datetime.now(timezone.utc)
        records = [self._refresh_record(r, now=now) for r in self._load()]
        if zone:
            records = [r for r in records if (r.zone or "").lower() == zone.lower()]
        sliced = records[:limit]
        if sliced:
            agree = sum(1 for r in sliced if r.model_agreement)
            rate = round(100.0 * agree / len(sliced), 1)
        else:
            rate = 0.0
        return FieldFloodReportListResponse(
            total=len(records),
            agreement_rate_pct=rate,
            reports=sliced,
        )

    def fuse_cell_depth(
        self,
        cell_id: str,
        prior_depth_cm: float,
        now: datetime | None = None,
    ) -> tuple[float, float, int]:
        """
        Fuse Module A's hydrological prior depth with active Bayesian-weighted
        observations in `cell_id`:

            mu_post = (1 - c_eff) * mu_prior + c_eff * d_report_weighted
        """
        records = self._load()
        if not records or not cell_id:
            return prior_depth_cm, 0.0, 0

        ref_time = now or datetime.now(timezone.utc)
        weighted_depth_sum = 0.0
        weight_sum = 0.0
        max_cred = 0.0
        active_count = 0

        for rec in records:
            if rec.nearest_cell_id != cell_id:
                continue
            cred, eff_w = compute_bayesian_credibility(rec, now=ref_time)
            # Ignore stale or disputed low-credibility reports
            if cred < 0.45 or eff_w < 0.15:
                continue
            weighted_depth_sum += eff_w * rec.depth_cm
            weight_sum += eff_w
            max_cred = max(max_cred, cred)
            active_count += 1

        if active_count == 0 or weight_sum <= 0.0:
            return prior_depth_cm, 0.0, 0

        report_mean_depth = weighted_depth_sum / weight_sum
        # Cap blending trust at 0.85 so physical hydrology prior always anchors extreme outliers
        blend_c = min(0.85, max_cred * (1.0 - math.exp(-0.7 * weight_sum)))
        fused = (1.0 - blend_c) * prior_depth_cm + blend_c * report_mean_depth
        return round(max(0.25, fused), 2), round(max_cred, 3), active_count


field_report_service = FieldReportService()
