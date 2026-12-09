import React from "react";
import { ArrowLeftRight, AlertTriangle, Navigation, ShieldCheck, Shield, X } from "lucide-react";
import { BENGALURU_HUBS } from "../data/bengaluruData";
import { VEHICLE_LABELS } from "../utils/routing";

export default function DirectionsPanel({
  startHubId,
  endHubId,
  onSelectStart,
  onSelectEnd,
  onSwap,
  vehicleType,
  onSelectVehicle,
  rainMm,
  onSelectRain,
  routes,
  selectedRouteType,
  onSelectRouteType,
  onStartNavigation,
  onClose,
}) {
  const safeRoute = routes?.safeRoute;
  const balancedRoute = routes?.balancedRoute;
  const standardRoute = routes?.standardRoute;

  const renderRouteCard = (route, typeKey, title, accentColor, badgeBg, IconComp) => {
    if (!route) return null;
    const isSelected = selectedRouteType === typeKey;
    const isDanger = typeKey === "standard" && route.riskScore >= 15;
    return (
      <div
        className={`route-card ${isSelected ? (isDanger ? "selected danger" : "selected") : ""}`}
        onClick={() => onSelectRouteType(typeKey)}
      >
        <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 8 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <IconComp size={17} color={accentColor} />
              <b style={{ color: accentColor, fontSize: 14 }}>{title}</b>
            </div>
            <div style={{ fontSize: 20, fontWeight: 700, margin: "4px 0", color: "var(--text-primary)" }}>
              {route.durationMins} min
              <span style={{ fontSize: 13, fontWeight: 500, color: "var(--text-secondary)", marginLeft: 8 }}>
                ({route.distanceKm} km)
              </span>
            </div>
            <div style={{ fontSize: 12, color: "var(--text-secondary)", display: "flex", gap: 10, flexWrap: "wrap" }}>
              {route.maxDepthCm !== undefined && (
                <span>💧 Max water: <b>{route.maxDepthCm} cm</b></span>
              )}
              {route.cvarMins !== undefined && (
                <span>⏱️ Worst case: <b>{route.cvarMins} min</b></span>
              )}
            </div>
          </div>
          <span
            style={{
              background: badgeBg,
              color: accentColor,
              padding: "4px 8px",
              borderRadius: 8,
              fontSize: 12,
              fontWeight: 700,
              whiteSpace: "nowrap",
            }}
          >
            {route.safetyConfidencePct !== undefined
              ? `Safe ${route.safetyConfidencePct}%`
              : `Risk ${route.riskScore}%`}
          </span>
        </div>
      </div>
    );
  };

  return (
    <div className="side-drawer">
      {/* Header */}
      <div className="drawer-header">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Navigation size={22} color="var(--g-blue)" />
          <b style={{ fontSize: 16 }}>Route Planner</b>
        </div>
        <button
          className="search-action-btn"
          onClick={onClose}
          style={{ width: 32, height: 32 }}
        >
          <X size={20} />
        </button>
      </div>

      <div className="drawer-body">
        {/* Origin / Destination Inputs */}
        <div
          style={{
            background: "var(--bg-elevated)",
            padding: 12,
            borderRadius: 12,
            marginBottom: 14,
            display: "flex",
            flexDirection: "column",
            gap: 8,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div style={{ width: 12, height: 12, borderRadius: "50%", background: "#1e8e3e", flexShrink: 0 }} />
            <select
              value={startHubId}
              onChange={(e) => onSelectStart(e.target.value)}
              style={{
                flex: 1,
                padding: "8px 12px",
                borderRadius: 8,
                border: "1px solid var(--border-color)",
                background: "var(--bg-surface)",
                color: "var(--text-primary)",
                fontSize: 14,
                outline: "none",
              }}
            >
              {BENGALURU_HUBS.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.name} {h.floodProne ? "⚠️" : ""}
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: "flex", justifyContent: "flex-end", paddingRight: 8 }}>
            <button
              onClick={onSwap}
              style={{
                background: "transparent",
                border: "none",
                cursor: "pointer",
                color: "var(--text-secondary)",
                display: "flex",
                alignItems: "center",
                gap: 4,
                fontSize: 12,
              }}
            >
              <ArrowLeftRight size={14} /> Swap
            </button>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div style={{ width: 12, height: 12, borderRadius: "50%", background: "#d93025", flexShrink: 0 }} />
            <select
              value={endHubId}
              onChange={(e) => onSelectEnd(e.target.value)}
              style={{
                flex: 1,
                padding: "8px 12px",
                borderRadius: 8,
                border: "1px solid var(--border-color)",
                background: "var(--bg-surface)",
                color: "var(--text-primary)",
                fontSize: 14,
                outline: "none",
              }}
            >
              {BENGALURU_HUBS.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.name} {h.floodProne ? "⚠️" : ""}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Vehicle Type Selector */}
        <div style={{ marginBottom: 12 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 6 }}>
            YOUR VEHICLE (Safe depth limit)
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 6 }}>
            {Object.entries(VEHICLE_LABELS).map(([key, info]) => {
              const active = vehicleType === key;
              return (
                <button
                  key={key}
                  onClick={() => onSelectVehicle?.(key)}
                  style={{
                    padding: "7px 4px",
                    borderRadius: 10,
                    border: active ? "2px solid var(--g-blue)" : "1px solid var(--border-color)",
                    background: active ? "var(--g-blue-subtle)" : "var(--bg-elevated)",
                    color: active ? "var(--g-blue)" : "var(--text-primary)",
                    cursor: "pointer",
                    fontSize: 12,
                    fontWeight: 600,
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    gap: 2,
                  }}
                >
                  <span style={{ fontSize: 16 }}>{info.icon}</span>
                  <span>{info.label}</span>
                  <span style={{ fontSize: 10, opacity: 0.8 }}>{info.safeCm} cm</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Rain Intensity Quick Selector */}
        <div style={{ marginBottom: 14 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 6 }}>
            RAIN LEVEL
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            {[
              { mm: 50, label: "Light (50mm)" },
              { mm: 100, label: "Moderate (100mm)" },
              { mm: 150, label: "Heavy (150mm)" },
              { mm: 200, label: "Severe (200mm)" },
            ].map((item) => (
              <button
                key={item.mm}
                onClick={() => onSelectRain?.(item.mm)}
                className={`chip ${rainMm === item.mm ? "active" : ""}`}
                style={{ flex: 1, height: 30, fontSize: 11, padding: "0 6px", justifyContent: "center" }}
              >
                {item.mm}mm
              </button>
            ))}
          </div>
        </div>

        {/* Route Comparisons */}
        <div style={{ marginBottom: 16 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 8 }}>
            CHOOSE ROUTE
          </div>

          {renderRouteCard(
            safeRoute,
            "safe",
            "Safest Route (Recommended)",
            "#1e8e3e",
            "var(--g-green-subtle)",
            ShieldCheck
          )}

          {balancedRoute &&
            renderRouteCard(
              balancedRoute,
              "balanced",
              "Balanced (Low Delay Risk)",
              "#1a73e8",
              "var(--g-blue-subtle)",
              Shield
            )}

          {standardRoute &&
            renderRouteCard(
              standardRoute,
              "standard",
              standardRoute.riskScore >= 15 ? "Fastest (Flood Risk)" : "Fastest Route",
              standardRoute.riskScore >= 15 ? "#d93025" : "#5f6368",
              standardRoute.riskScore >= 15 ? "var(--g-red-subtle)" : "var(--bg-elevated)",
              AlertTriangle
            )}
        </div>

        {/* Steps Preview */}
        {(selectedRouteType === "safe"
          ? safeRoute
          : selectedRouteType === "balanced"
          ? balancedRoute
          : standardRoute) && (
          <div style={{ marginBottom: 20 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 8 }}>
              ROAD SEGMENTS
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              {(selectedRouteType === "safe"
                ? safeRoute
                : selectedRouteType === "balanced"
                ? balancedRoute
                : standardRoute
              )?.steps.map((st, i) => (
                <div
                  key={i}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    fontSize: 12,
                    padding: "6px 10px",
                    borderRadius: 6,
                    background: st.isProne ? "var(--g-red-subtle)" : "var(--bg-elevated)",
                  }}
                >
                  <span style={{ color: st.isProne ? "var(--g-red)" : "inherit" }}>
                    {i + 1}. {st.name}
                  </span>
                  <span style={{ fontSize: 11, color: "var(--text-secondary)", whiteSpace: "nowrap" }}>
                    {st.distKm} km {st.meanDepthCm ? `• ${Math.round(st.meanDepthCm)}cm` : ""} {st.isProne ? "⚠️" : ""}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Start Navigation CTA */}
        <button
          className="btn-primary"
          style={{ width: "100%", height: 48, fontSize: 16 }}
          onClick={onStartNavigation}
        >
          <Navigation size={18} />
          Start Safe Navigation
        </button>
      </div>
    </div>
  );
}
