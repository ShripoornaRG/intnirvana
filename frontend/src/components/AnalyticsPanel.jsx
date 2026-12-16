import React, { useState, useEffect } from "react";
import {
  Activity,
  BarChart3,
  Droplets,
  Route,
  ShieldCheck,
  ThumbsDown,
  ThumbsUp,
  X,
  Play,
} from "lucide-react";
import {
  fetchHydrologyPoint,
  fetchBenchmarkComparison,
  fetchLiveReports,
  verifyFieldReport,
  fetchDrainageHealth,
} from "../utils/api";
import { VEHICLE_LABELS } from "../utils/routing";

export default function AnalyticsPanel({
  startPoint,
  endPoint,
  vehicleType,
  rainMm,
  maxFailureProb,
  onChangeMaxFailureProb,
  cvarWeight,
  onChangeCvarWeight,
  routes,
  selectedRouteType,
  onClose,
}) {
  const [activeTab, setActiveTab] = useState("moduleA"); // moduleA | moduleC | moduleB | benchmark
  const [hydroData, setHydroData] = useState(null);
  const [hydroStatus, setHydroStatus] = useState("loading"); // loading | live | offline
  const [drainHealth, setDrainHealth] = useState(null);
  const [liveReports, setLiveReports] = useState([]);
  const [reportsOffline, setReportsOffline] = useState(false);
  const [benchData, setBenchData] = useState(null);
  const [benchLoading, setBenchLoading] = useState(false);
  const [benchError, setBenchError] = useState(null);

  const computeLocalHydroFallback = (lat, lon, rain) => {
    const cn = 84.0;
    const s = 25400 / cn - 254;
    const ia = 0.2 * s;
    const q = rain > ia ? Math.pow(rain - ia, 2) / (rain + 0.8 * s) : 0;
    const drainCap = 12.5;
    const excess = Math.max(0, q - drainCap);
    const meanCm = Number((excess * 0.42 + (rain >= 100 ? 4.5 : 1.5)).toFixed(1));
    const p95Cm = Number((meanCm * 1.85).toFixed(1));
    const failProb = (limitCm) => {
      if (meanCm <= 0.1) return 0;
      const ratio = meanCm / limitCm;
      return Math.min(0.99, Math.max(0.01, Number((1 / (1 + Math.exp(-3.2 * (ratio - 1)))).toFixed(2))));
    };
    return {
      cell_id: "LOCAL-EST",
      zone: `${lat.toFixed(3)}, ${lon.toFixed(3)}`,
      scs_cn: cn,
      runoff_mm: Number(q.toFixed(1)),
      effective_drain_cap_mm_hr: drainCap,
      fused_mean_depth_cm: meanCm,
      p95_depth_cm: p95Cm,
      vehicle_failure_probs: {
        two_wheeler: failProb(15),
        car: failProb(25),
        suv: failProb(40),
        ambulance: failProb(50),
      },
      isOfflineEstimate: true,
    };
  };

  // Fetch Module A hydrology at startPoint & drainage health
  useEffect(() => {
    if (!startPoint) return;
    let cancelled = false;
    setHydroStatus("loading");
    fetchHydrologyPoint({
      lat: startPoint.lat,
      lon: startPoint.lon,
      rainMm,
      vehicleType,
    }).then((res) => {
      if (cancelled) return;
      if (res) {
        setHydroData(res);
        setHydroStatus("live");
      } else {
        setHydroData(computeLocalHydroFallback(startPoint.lat, startPoint.lon, rainMm));
        setHydroStatus("offline");
      }
    });
    return () => {
      cancelled = true;
    };
  }, [startPoint, rainMm, vehicleType]);

  useEffect(() => {
    fetchDrainageHealth().then((d) => {
      if (d) setDrainHealth(d);
    });
    fetchLiveReports().then((r) => {
      if (r?.reports) {
        setLiveReports(r.reports);
        setReportsOffline(false);
      } else {
        setReportsOffline(true);
      }
    });
  }, []);

  const runBenchmark = async () => {
    if (!startPoint || !endPoint) return;
    setBenchLoading(true);
    setBenchError(null);
    const res = await fetchBenchmarkComparison({
      origin: startPoint,
      destination: endPoint,
      vehicleType,
      maxFailureProb,
    });
    if (res?.results) {
      setBenchData(res);
    } else {
      setBenchError("Backend benchmark unavailable or timed out. Ensure FastAPI is running on localhost:8000.");
    }
    setBenchLoading(false);
  };

  const activeRoute =
    selectedRouteType === "safe"
      ? routes?.safeRoute
      : selectedRouteType === "balanced"
      ? routes?.balancedRoute || routes?.safeRoute
      : routes?.standardRoute;

  const tabs = [
    { id: "moduleA", label: "Module A: Hydrology", icon: Droplets },
    { id: "moduleC", label: "Module C: CVaR", icon: Route },
    { id: "moduleB", label: "Module B: Bayesian", icon: ShieldCheck },
    { id: "benchmark", label: "Benchmark", icon: BarChart3 },
  ];

  return (
    <div
      className="floating-card"
      style={{
        position: "absolute",
        top: 16,
        right: 16,
        bottom: 16,
        width: "min(520px, calc(100vw - 32px))",
        zIndex: 1004,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
        borderRadius: 14,
      }}
    >
      {/* Header */}
      <div
        style={{
          padding: "14px 18px",
          borderBottom: "1px solid var(--border-color)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          background: "var(--bg-elevated)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Activity size={19} color="var(--g-blue)" />
          <div>
            <b style={{ fontSize: 15 }}>NIRVANA 2.0 Mathematical Console</b>
            <div style={{ fontSize: 11, color: "var(--text-secondary)" }}>
              Live Telemetry • SCS-CN + Chance-Constrained CVaR + Bayesian Fusion
            </div>
          </div>
        </div>
        <button className="search-action-btn" onClick={onClose} style={{ width: 30, height: 30 }}>
          <X size={18} />
        </button>
      </div>

      {/* Tab Bar */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(4, 1fr)",
          borderBottom: "1px solid var(--border-color)",
          background: "var(--bg-surface)",
        }}
      >
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              style={{
                padding: "10px 6px",
                border: "none",
                borderBottom: active ? "2px solid var(--g-blue)" : "2px solid transparent",
                background: active ? "var(--g-blue-subtle)" : "transparent",
                color: active ? "var(--g-blue)" : "var(--text-secondary)",
                fontSize: 11,
                fontWeight: 700,
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                gap: 4,
              }}
            >
              <Icon size={13} />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* Body */}
      <div style={{ padding: 16, overflowY: "auto", flex: 1, display: "flex", flexDirection: "column", gap: 12 }}>
        {/* TAB 1: MODULE A */}
        {activeTab === "moduleA" && (
          <>
            <div
              style={{
                background: "var(--bg-elevated)",
                padding: 12,
                borderRadius: 10,
                border: "1px solid var(--border-color)",
                fontSize: 12,
              }}
            >
              <b>SCS-CN Runoff & Log-Normal Ponding Model</b>
              <div style={{ fontFamily: "monospace", fontSize: 11, marginTop: 6, color: "var(--g-blue)" }}>
                S = 25400/CN − 254 &nbsp;|&nbsp; Q = (P − 0.2S)² / (P + 0.8S)
                <br />
                D_e ~ LogNormal(μ_ln, σ_ln) &nbsp;|&nbsp; P(D_e &gt; D_safe) = 1 − Φ((ln D_safe − μ_ln)/σ_ln)
              </div>
            </div>

            {hydroStatus === "offline" && (
              <div
                style={{
                  background: "var(--g-amber-subtle)",
                  color: "var(--g-amber)",
                  padding: "8px 10px",
                  borderRadius: 8,
                  fontSize: 11,
                  fontWeight: 600,
                }}
              >
                Backend offline — showing local SCS-CN estimate. Start FastAPI on port 8000 for live ML cell telemetry.
              </div>
            )}

            {hydroData ? (
              <>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8 }}>
                  {[
                    { k: "Grid Cell", v: `${hydroData.cell_id} (${hydroData.zone})` },
                    { k: "SCS Curve No.", v: `${hydroData.scs_cn}` },
                    { k: "Direct Runoff Q", v: `${hydroData.runoff_mm} mm` },
                    { k: "Eff. Drain Cap", v: `${hydroData.effective_drain_cap_mm_hr} mm/hr` },
                    { k: "Mean Depth μ", v: `${hydroData.fused_mean_depth_cm} cm` },
                    { k: "95% Tail p95", v: `${hydroData.p95_depth_cm} cm` },
                  ].map((m) => (
                    <div
                      key={m.k}
                      style={{
                        background: "var(--bg-elevated)",
                        padding: "8px 10px",
                        borderRadius: 8,
                        border: "1px solid var(--border-color)",
                      }}
                    >
                      <div style={{ fontSize: 10, color: "var(--text-secondary)" }}>{m.k}</div>
                      <div style={{ fontSize: 13, fontWeight: 700, marginTop: 2 }}>{m.v}</div>
                    </div>
                  ))}
                </div>

                {/* Vehicle Exceedance Probabilities */}
                <div
                  style={{
                    background: "var(--bg-elevated)",
                    padding: 12,
                    borderRadius: 10,
                    border: "1px solid var(--border-color)",
                  }}
                >
                  <b style={{ fontSize: 12 }}>Vehicle Failure Probability P(D_e &gt; D_safe(v))</b>
                  <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 8 }}>
                    {Object.entries(VEHICLE_LABELS).map(([k, info]) => {
                      const p = hydroData.vehicle_failure_probs?.[k] ?? 0;
                      const pct = Math.round(p * 100);
                      const barColor = pct >= 25 ? "#d93025" : pct >= 8 ? "#f29900" : "#1e8e3e";
                      return (
                        <div key={k} style={{ fontSize: 12 }}>
                          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 3 }}>
                            <span>
                              {info.icon} {info.label} (limit {info.safeCm} cm)
                            </span>
                            <b style={{ color: barColor }}>{pct}% fail</b>
                          </div>
                          <div style={{ height: 6, background: "var(--border-color)", borderRadius: 4, overflow: "hidden" }}>
                            <div style={{ width: `${Math.max(2, pct)}%`, height: "100%", background: barColor }} />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </>
            ) : (
              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>Loading hydrology telemetry...</div>
            )}

            {drainHealth && (
              <div
                style={{
                  background: "var(--bg-elevated)",
                  padding: 12,
                  borderRadius: 10,
                  border: "1px solid var(--border-color)",
                  fontSize: 12,
                }}
              >
                <b>City-Wide OSM Drainage Dataset (ML)</b>
                <div style={{ marginTop: 6, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6, fontSize: 11 }}>
                  <span>Segments: <b>{drainHealth.total_segments?.toLocaleString()}</b></span>
                  <span>Network: <b>{drainHealth.total_network_km} km</b></span>
                  <span>Silted &gt;30%: <b>{drainHealth.pct_silted_above_30pct}%</b></span>
                  <span>Choke Points: <b>{drainHealth.pct_choke_points}%</b></span>
                </div>
              </div>
            )}
          </>
        )}

        {/* TAB 2: MODULE C */}
        {activeTab === "moduleC" && (
          <>
            <div
              style={{
                background: "var(--bg-elevated)",
                padding: 12,
                borderRadius: 10,
                border: "1px solid var(--border-color)",
                fontSize: 12,
              }}
            >
              <b>Chance-Constrained & CVaR-95 Optimization</b>
              <div style={{ fontFamily: "monospace", fontSize: 11, marginTop: 6, color: "var(--g-blue)" }}>
                min (1 − γ)·E[T(p)] + γ·CVaR_0.95(T(p))
                <br />
                s.t. 1 − ∏(1 − p_e(v)) ≤ α &nbsp;(M = 100 storm scenarios)
              </div>
            </div>

            {/* Interactive alpha & gamma controls */}
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              <div style={{ background: "var(--bg-elevated)", padding: 10, borderRadius: 8, border: "1px solid var(--border-color)" }}>
                <div style={{ fontSize: 11, fontWeight: 600 }}>Max Failure α: {Math.round(maxFailureProb * 100)}%</div>
                <div style={{ display: "flex", gap: 4, marginTop: 6 }}>
                  {[0.01, 0.05, 0.10, 0.20].map((a) => (
                    <button
                      key={a}
                      onClick={() => onChangeMaxFailureProb?.(a)}
                      className={`chip ${maxFailureProb === a ? "active" : ""}`}
                      style={{ height: 26, fontSize: 11, padding: "0 8px", flex: 1, justifyContent: "center" }}
                    >
                      {Math.round(a * 100)}%
                    </button>
                  ))}
                </div>
              </div>

              <div style={{ background: "var(--bg-elevated)", padding: 10, borderRadius: 8, border: "1px solid var(--border-color)" }}>
                <div style={{ fontSize: 11, fontWeight: 600 }}>CVaR Weight γ: {cvarWeight}</div>
                <div style={{ display: "flex", gap: 4, marginTop: 6 }}>
                  {[0.0, 0.35, 0.70, 1.0].map((g) => (
                    <button
                      key={g}
                      onClick={() => onChangeCvarWeight?.(g)}
                      className={`chip ${cvarWeight === g ? "active" : ""}`}
                      style={{ height: 26, fontSize: 11, padding: "0 8px", flex: 1, justifyContent: "center" }}
                    >
                      {g}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Route Comparison Table */}
            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11 }}>
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--border-color)", textAlign: "left", color: "var(--text-secondary)" }}>
                    <th style={{ padding: "6px 4px" }}>Route</th>
                    <th style={{ padding: "6px 4px" }}>E[T]</th>
                    <th style={{ padding: "6px 4px" }}>CVaR-95</th>
                    <th style={{ padding: "6px 4px" }}>P_fail</th>
                    <th style={{ padding: "6px 4px" }}>Max D</th>
                  </tr>
                </thead>
                <tbody>
                  {[routes?.safeRoute, routes?.balancedRoute, routes?.standardRoute]
                    .filter(Boolean)
                    .map((r, i) => (
                      <tr key={i} style={{ borderBottom: "1px solid var(--border-color)" }}>
                        <td style={{ padding: "7px 4px", fontWeight: 600 }}>{(r.name || "Route").split(" (")[0]}</td>
                        <td style={{ padding: "7px 4px" }}>{r.durationMins}m</td>
                        <td style={{ padding: "7px 4px" }}>{r.cvarMins ?? r.durationMins}m</td>
                        <td style={{ padding: "7px 4px", color: r.riskScore > maxFailureProb * 100 ? "#d93025" : "#1e8e3e", fontWeight: 700 }}>
                          {r.riskScore}%
                        </td>
                        <td style={{ padding: "7px 4px" }}>{r.maxDepthCm ?? 0} cm</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>

            {/* Per-Segment Telemetry */}
            {activeRoute?.steps && (
              <div>
                <b style={{ fontSize: 12 }}>Active Route Edge Telemetry ({activeRoute.steps.length} edges)</b>
                <div style={{ marginTop: 6, maxHeight: 190, overflowY: "auto", border: "1px solid var(--border-color)", borderRadius: 8 }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11 }}>
                    <thead>
                      <tr style={{ background: "var(--bg-elevated)", textAlign: "left" }}>
                        <th style={{ padding: "6px 8px" }}>Segment</th>
                        <th style={{ padding: "6px 8px" }}>Dist</th>
                        <th style={{ padding: "6px 8px" }}>Depth</th>
                      </tr>
                    </thead>
                    <tbody>
                      {activeRoute.steps.map((s, idx) => (
                        <tr key={idx} style={{ borderTop: "1px solid var(--border-color)" }}>
                          <td style={{ padding: "5px 8px" }}>{s.name}</td>
                          <td style={{ padding: "5px 8px" }}>{s.distKm} km</td>
                          <td style={{ padding: "5px 8px", fontWeight: 600, color: s.isProne ? "#d93025" : "inherit" }}>
                            {s.meanDepthCm ?? 0} cm
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}

        {/* TAB 3: MODULE B */}
        {activeTab === "moduleB" && (
          <>
            <div
              style={{
                background: "var(--bg-elevated)",
                padding: 12,
                borderRadius: 10,
                border: "1px solid var(--border-color)",
                fontSize: 12,
              }}
            >
              <b>Beta-Binomial Credibility & Half-Life Decay</b>
              <div style={{ fontFamily: "monospace", fontSize: 11, marginTop: 6, color: "var(--g-blue)" }}>
                α(t) = α_0 + Σ w_k·exp(−λΔt) &nbsp;|&nbsp; c(t) = α(t)/(α(t)+β(t))
                <br />
                μ_post = (1 − c(t))·μ_prior + c(t)·d_report &nbsp;(t_½ = 4.0h)
              </div>
            </div>

            {liveReports.length === 0 ? (
              <div style={{ fontSize: 12, color: "var(--text-secondary)", padding: 12 }}>
                {reportsOffline
                  ? "Backend offline — live Bayesian reports require FastAPI on localhost:8000."
                  : 'No backend reports submitted yet. Use "Report" to submit one and watch Bayesian credibility update live.'}
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {liveReports.slice(0, 10).map((rep) => (
                  <div
                    key={rep.report_id}
                    style={{
                      padding: 10,
                      borderRadius: 8,
                      border: "1px solid var(--border-color)",
                      background: "var(--bg-elevated)",
                      fontSize: 12,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <b>{rep.zone || "Bengaluru"} • {rep.depth_cm} cm</b>
                      <span style={{ color: "var(--g-blue)", fontWeight: 700 }}>
                        c(t) = {Math.round((rep.credibility_score || 0.5) * 100)}%
                      </span>
                    </div>
                    <div style={{ fontSize: 11, color: "var(--text-secondary)", marginTop: 2 }}>
                      {rep.notes || "Field waterlogging"} • ML Agree: {rep.model_agreement ? "Yes" : "No"} • Weight: {rep.effective_weight}
                    </div>
                    <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
                      <button
                        className="chip"
                        style={{ height: 26, fontSize: 11, padding: "0 10px" }}
                        onClick={async () => {
                          const upd = await verifyFieldReport(rep.report_id, "confirm");
                          if (upd) {
                            setLiveReports((prev) =>
                              prev.map((x) => (x.report_id === upd.report_id ? upd : x))
                            );
                          }
                        }}
                      >
                        <ThumbsUp size={11} /> Confirm ({rep.upvotes})
                      </button>
                      <button
                        className="chip"
                        style={{ height: 26, fontSize: 11, padding: "0 10px" }}
                        onClick={async () => {
                          const upd = await verifyFieldReport(rep.report_id, "dispute");
                          if (upd) {
                            setLiveReports((prev) =>
                              prev.map((x) => (x.report_id === upd.report_id ? upd : x))
                            );
                          }
                        }}
                      >
                        <ThumbsDown size={11} /> Dispute ({rep.disputes})
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}

        {/* TAB 4: BENCHMARK */}
        {activeTab === "benchmark" && (
          <>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                Compare algorithms across 50, 100, 150, 200 mm rain
              </div>
              <button className="btn-primary" style={{ height: 34, fontSize: 12, padding: "0 14px" }} onClick={runBenchmark}>
                <Play size={13} /> {benchLoading ? "Running..." : "Run Benchmark"}
              </button>
            </div>

            {benchError && (
              <div
                style={{
                  fontSize: 12,
                  color: "#d93025",
                  padding: 10,
                  background: "var(--g-red-subtle)",
                  borderRadius: 8,
                }}
              >
                {benchError}
              </div>
            )}

            {benchData?.results ? (
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 11 }}>
                  <thead>
                    <tr style={{ borderBottom: "1px solid var(--border-color)", textAlign: "left", color: "var(--text-secondary)" }}>
                      <th style={{ padding: "6px 4px" }}>Rain</th>
                      <th style={{ padding: "6px 4px" }}>Method</th>
                      <th style={{ padding: "6px 4px" }}>E[T]</th>
                      <th style={{ padding: "6px 4px" }}>CVaR-95</th>
                      <th style={{ padding: "6px 4px" }}>Fail%</th>
                      <th style={{ padding: "6px 4px" }}>ms</th>
                    </tr>
                  </thead>
                  <tbody>
                    {benchData.results.map((r, i) => (
                      <tr key={i} style={{ borderBottom: "1px solid var(--border-color)" }}>
                        <td style={{ padding: "6px 4px", fontWeight: 700 }}>{r.rain_24h_mm}</td>
                        <td style={{ padding: "6px 4px" }}>{r.method.replace(" (Chance-Constrained + CVaR + Bayesian)", "")}</td>
                        <td style={{ padding: "6px 4px" }}>{r.expected_time_min}m</td>
                        <td style={{ padding: "6px 4px" }}>{r.cvar_95_time_min}m</td>
                        <td style={{ padding: "6px 4px", color: r.satisfies_constraint ? "#1e8e3e" : "#d93025", fontWeight: 700 }}>
                          {r.route_failure_prob_pct}%
                        </td>
                        <td style={{ padding: "6px 4px" }}>{r.runtime_ms}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div style={{ fontSize: 12, color: "var(--text-secondary)", padding: 16, textAlign: "center", background: "var(--bg-elevated)", borderRadius: 10 }}>
                Click <b>Run Benchmark</b> to execute a live experimental comparison for your current Start &amp; Drop coordinates.
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
