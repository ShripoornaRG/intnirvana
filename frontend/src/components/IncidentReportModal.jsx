import React, { useState } from "react";
import { X, ThumbsUp, ThumbsDown, PlusCircle, CheckCircle2 } from "lucide-react";
import { BENGALURU_HUBS } from "../data/bengaluruData";
import { submitFieldReport, verifyFieldReport } from "../utils/api";

export default function IncidentReportModal({
  userLocation,
  incidents,
  rainMm = 100,
  onAddIncident,
  onUpvoteIncident,
  onDisputeIncident,
  onClose,
}) {
  const [activeTab, setActiveTab] = useState("report"); // 'report' | 'active'
  const [incidentType, setIncidentType] = useState("tree");
  const [depthCm, setDepthCm] = useState(30);
  const [title, setTitle] = useState("");
  const [selectedHubId, setSelectedHubId] = useState(BENGALURU_HUBS[0].id);
  const [useCurrentLoc, setUseCurrentLoc] = useState(true);
  const [submitted, setSubmitted] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const chosenHub = BENGALURU_HUBS.find((h) => h.id === selectedHubId);
    const lat = useCurrentLoc ? userLocation.lat : chosenHub.lat;
    const lon = useCurrentLoc ? userLocation.lon : chosenHub.lon;
    const locationName = useCurrentLoc
      ? "Current Location (Bengaluru)"
      : chosenHub.name;

    const defaultTitle =
      incidentType === "tree"
        ? "Fallen Tree Blocking Road"
        : incidentType === "flood"
        ? `Waterlogging (~${depthCm} cm) on Road`
        : incidentType === "drain"
        ? "Overflowing Stormwater Drain"
        : "Road Disruption & Traffic Gridlock";

    const reportDepth = incidentType === "flood" || incidentType === "drain" ? depthCm : 35;

    // Submit to backend Module B Bayesian service
    const backendRecord = await submitFieldReport({
      lat,
      lon,
      depthCm: reportDepth,
      rainMm,
      notes: title.trim() || defaultTitle,
    });

    const newReport = {
      id: backendRecord?.report_id || `rep-${Date.now()}`,
      backendId: backendRecord?.report_id || null,
      type: incidentType,
      title: title.trim() || defaultTitle,
      locationName,
      lat,
      lon,
      depthCm: reportDepth,
      reportedAt: "Just now",
      upvotes: backendRecord?.upvotes ?? 1,
      disputes: backendRecord?.disputes ?? 0,
      credibilityScore: backendRecord?.credibility_score ?? 0.65,
      status:
        (backendRecord?.credibility_score ?? 0.65) >= 0.7
          ? "Verified Hazard"
          : "Active Report",
      severity: reportDepth >= 30 || incidentType === "flood" ? "Critical" : "High",
      blocksRoad: true,
    };

    onAddIncident(newReport);
    setSubmitted(true);
    setTimeout(() => {
      onClose();
    }, 1100);
  };

  return (
    <div
      style={{
        position: "fixed",
        top: 0,
        left: 0,
        width: "100vw",
        height: "100vh",
        background: "rgba(0,0,0,0.5)",
        zIndex: 2000,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 16,
      }}
      onClick={onClose}
    >
      <div
        className="floating-card"
        style={{
          width: "100%",
          maxWidth: 480,
          maxHeight: "85vh",
          display: "flex",
          flexDirection: "column",
          overflow: "hidden",
          borderRadius: 16,
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div
          style={{
            padding: "16px 20px",
            borderBottom: "1px solid var(--border-color)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div>
            <b style={{ fontSize: 17 }}>Crowdsourced Disruptions</b>
            <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
              Where Is My Train style citizen reporting & confirmation
            </div>
          </div>
          <button className="search-action-btn" onClick={onClose}>
            <X size={20} />
          </button>
        </div>

        {/* Tab Switcher */}
        <div
          style={{
            display: "flex",
            borderBottom: "1px solid var(--border-color)",
            background: "var(--bg-elevated)",
          }}
        >
          <button
            onClick={() => setActiveTab("report")}
            style={{
              flex: 1,
              padding: "10px",
              border: "none",
              background: activeTab === "report" ? "var(--bg-surface)" : "transparent",
              color: activeTab === "report" ? "var(--g-blue)" : "var(--text-secondary)",
              fontWeight: 600,
              fontSize: 14,
              borderBottom: activeTab === "report" ? "2px solid var(--g-blue)" : "none",
              cursor: "pointer",
            }}
          >
            + Report Disruption
          </button>
          <button
            onClick={() => setActiveTab("active")}
            style={{
              flex: 1,
              padding: "10px",
              border: "none",
              background: activeTab === "active" ? "var(--bg-surface)" : "transparent",
              color: activeTab === "active" ? "var(--g-blue)" : "var(--text-secondary)",
              fontWeight: 600,
              fontSize: 14,
              borderBottom: activeTab === "active" ? "2px solid var(--g-blue)" : "none",
              cursor: "pointer",
            }}
          >
            Active Reports ({incidents.length})
          </button>
        </div>

        {/* Tab 1: Submit Form */}
        {activeTab === "report" && (
          <form onSubmit={handleSubmit} style={{ padding: "16px 20px", overflowY: "auto", flex: 1 }}>
            {submitted ? (
              <div style={{ textAlign: "center", padding: "40px 0" }}>
                <CheckCircle2 size={48} color="#1e8e3e" style={{ margin: "0 auto 12px" }} />
                <b style={{ fontSize: 18, color: "#1e8e3e" }}>Report Published!</b>
                <p style={{ fontSize: 14, color: "var(--text-secondary)", marginTop: 4 }}>
                  Other commuters will be routed around this disruption.
                </p>
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                {/* Type Selection */}
                <div>
                  <label style={{ fontSize: 13, fontWeight: 600, display: "block", marginBottom: 8 }}>
                    Disruption Type
                  </label>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    {[
                      { id: "tree", label: "Fallen Tree", icon: "🌳" },
                      { id: "flood", label: "Waterlogging", icon: "🌊" },
                      { id: "drain", label: "Open / Flooded Drain", icon: "🕳️" },
                      { id: "traffic", label: "Road Blocked", icon: "🚧" },
                    ].map((item) => (
                      <div
                        key={item.id}
                        onClick={() => setIncidentType(item.id)}
                        style={{
                          padding: "10px 12px",
                          borderRadius: 8,
                          border: incidentType === item.id ? "2px solid var(--g-blue)" : "1px solid var(--border-color)",
                          background: incidentType === item.id ? "var(--g-blue-subtle)" : "var(--bg-elevated)",
                          cursor: "pointer",
                          display: "flex",
                          alignItems: "center",
                          gap: 8,
                          fontSize: 13,
                          fontWeight: 500,
                        }}
                      >
                        <span style={{ fontSize: 18 }}>{item.icon}</span>
                        <span>{item.label}</span>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Location Selection */}
                <div>
                  <label style={{ fontSize: 13, fontWeight: 600, display: "block", marginBottom: 6 }}>
                    Location
                  </label>
                  <div style={{ display: "flex", gap: 12, marginBottom: 8 }}>
                    <label style={{ fontSize: 13, display: "flex", alignItems: "center", gap: 6 }}>
                      <input
                        type="radio"
                        checked={useCurrentLoc}
                        onChange={() => setUseCurrentLoc(true)}
                      />
                      Current GPS Location
                    </label>
                    <label style={{ fontSize: 13, display: "flex", alignItems: "center", gap: 6 }}>
                      <input
                        type="radio"
                        checked={!useCurrentLoc}
                        onChange={() => setUseCurrentLoc(false)}
                      />
                      Select Bengaluru Hub
                    </label>
                  </div>

                  {!useCurrentLoc && (
                    <select
                      value={selectedHubId}
                      onChange={(e) => setSelectedHubId(e.target.value)}
                      style={{
                        width: "100%",
                        padding: "8px 12px",
                        borderRadius: 8,
                        border: "1px solid var(--border-color)",
                        background: "var(--bg-surface)",
                        color: "var(--text-primary)",
                        fontSize: 13,
                      }}
                    >
                      {BENGALURU_HUBS.map((h) => (
                        <option key={h.id} value={h.id}>
                          {h.name}
                        </option>
                      ))}
                    </select>
                  )}
                </div>

                {/* Water Depth (for Waterlogging / Drain) */}
                {(incidentType === "flood" || incidentType === "drain") && (
                  <div>
                    <label style={{ fontSize: 13, fontWeight: 600, display: "block", marginBottom: 6 }}>
                      Water Depth
                    </label>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 6 }}>
                      {[
                        { cm: 12, label: "Ankle (~12cm)" },
                        { cm: 30, label: "Knee (~30cm)" },
                        { cm: 50, label: "Deep (~50cm+)" },
                      ].map((d) => (
                        <button
                          type="button"
                          key={d.cm}
                          onClick={() => setDepthCm(d.cm)}
                          className={`chip ${depthCm === d.cm ? "active" : ""}`}
                          style={{ height: 32, fontSize: 12, justifyContent: "center" }}
                        >
                          {d.label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* Optional Note */}
                <div>
                  <label style={{ fontSize: 13, fontWeight: 600, display: "block", marginBottom: 6 }}>
                    Quick Note (Optional)
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. 2 lanes blocked, near metro pillar 128"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    style={{
                      width: "100%",
                      padding: "8px 12px",
                      borderRadius: 8,
                      border: "1px solid var(--border-color)",
                      background: "var(--bg-surface)",
                      color: "var(--text-primary)",
                      fontSize: 13,
                    }}
                  />
                </div>

                <button
                  type="submit"
                  className="btn-primary"
                  style={{ width: "100%", height: 44, marginTop: 8 }}
                >
                  <PlusCircle size={16} /> Publish Report for Commuters
                </button>
              </div>
            )}
          </form>
        )}

        {/* Tab 2: Active Reports with Upvotes */}
        {activeTab === "active" && (
          <div style={{ padding: "16px 20px", overflowY: "auto", flex: 1, display: "flex", flexDirection: "column", gap: 10 }}>
            {incidents.map((inc) => (
              <div
                key={inc.id}
                style={{
                  border: "1px solid var(--border-color)",
                  borderRadius: 10,
                  padding: 12,
                  background: "var(--bg-elevated)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                  <div>
                    <b style={{ fontSize: 14 }}>{inc.title}</b>
                    <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 2 }}>
                      📍 {inc.locationName} • {inc.reportedAt}
                    </div>
                  </div>
                  <span
                    style={{
                      background: inc.type === "flood" ? "var(--g-red-subtle)" : "var(--g-amber-subtle)",
                      color: inc.type === "flood" ? "var(--g-red)" : "var(--g-amber)",
                      padding: "2px 8px",
                      borderRadius: 6,
                      fontSize: 11,
                      fontWeight: 600,
                    }}
                  >
                    {inc.status}
                  </span>
                </div>

                <div style={{ marginTop: 10, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <span style={{ fontSize: 11, fontWeight: 700, color: "var(--g-blue)" }}>
                    Trust: {Math.round((inc.credibilityScore ?? 0.72) * 100)}%
                  </span>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
                      onClick={async () => {
                        if (inc.backendId) await verifyFieldReport(inc.backendId, "confirm");
                        onUpvoteIncident(inc.id);
                      }}
                      style={{
                        background: "var(--g-green-subtle)",
                        color: "var(--g-green)",
                        border: "1px solid var(--g-green)",
                        borderRadius: 16,
                        padding: "4px 10px",
                        fontSize: 12,
                        fontWeight: 600,
                        cursor: "pointer",
                        display: "flex",
                        alignItems: "center",
                        gap: 4,
                      }}
                    >
                      <ThumbsUp size={12} /> Confirm ({inc.upvotes})
                    </button>
                    {onDisputeIncident && (
                      <button
                        onClick={async () => {
                          if (inc.backendId) await verifyFieldReport(inc.backendId, "dispute");
                          onDisputeIncident(inc.id);
                        }}
                        style={{
                          background: "var(--bg-surface)",
                          color: "var(--text-secondary)",
                          border: "1px solid var(--border-color)",
                          borderRadius: 16,
                          padding: "4px 10px",
                          fontSize: 12,
                          fontWeight: 600,
                          cursor: "pointer",
                          display: "flex",
                          alignItems: "center",
                          gap: 4,
                        }}
                      >
                        <ThumbsDown size={12} /> Cleared
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

