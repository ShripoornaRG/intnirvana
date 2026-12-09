import React from "react";
import { Layers, X } from "lucide-react";

export default function LayersModal({ visibleLayers, onToggleLayer, onClose }) {
  const layerOptions = [
    { key: "waterDepth", label: "Water Depth (Module A)", desc: "Est. street water level (cm) & vehicle risk", icon: "🌊" },
    { key: "drainage", label: "Drainage Network (ML)", desc: "OSM storm drains, silt & choke points", icon: "🚰" },
    { key: "thresholds", label: "Rain Thresholds", desc: "Critical rain mm per zone", icon: "🌧️" },
    { key: "hotspots", label: "Flood Hotspots", desc: "Waterlogged underpasses & choke points", icon: "⚠️" },
    { key: "hospitals", label: "Emergency Hospitals", desc: "16 major trauma & medical centers", icon: "🏥" },
    { key: "incidents", label: "Crowdsourced Reports", desc: "Citizen reports with Bayesian trust", icon: "🚧" },
    { key: "lakes", label: "Lakes & Water Bodies", desc: "Bellandur, Varthur, Hebbal basins", icon: "💧" },
  ];

  return (
    <div
      style={{
        position: "absolute",
        right: 72,
        bottom: 24,
        zIndex: 1001,
        width: 320,
      }}
      className="floating-card"
    >
      <div
        style={{
          padding: "12px 16px",
          borderBottom: "1px solid var(--border-color)",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Layers size={18} color="var(--g-blue)" />
          <b style={{ fontSize: 14 }}>Map Layers</b>
        </div>
        <button className="search-action-btn" onClick={onClose} style={{ width: 28, height: 28 }}>
          <X size={16} />
        </button>
      </div>

      <div style={{ padding: "12px 16px", display: "flex", flexDirection: "column", gap: 10 }}>
        {layerOptions.map((opt) => (
          <label
            key={opt.key}
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              cursor: "pointer",
              fontSize: 13,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span>{opt.icon}</span>
              <div>
                <b>{opt.label}</b>
                <div style={{ fontSize: 11, color: "var(--text-secondary)" }}>{opt.desc}</div>
              </div>
            </div>
            <input
              type="checkbox"
              checked={visibleLayers[opt.key]}
              onChange={() => onToggleLayer(opt.key)}
              style={{ width: 16, height: 16, cursor: "pointer" }}
            />
          </label>
        ))}
      </div>
    </div>
  );
}

