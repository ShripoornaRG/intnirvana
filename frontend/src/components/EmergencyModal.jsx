import React from "react";
import { Phone, Navigation, X, HeartPulse } from "lucide-react";
import { BENGALURU_HOSPITALS } from "../data/bengaluruData";

export default function EmergencyModal({
  userLocation,
  onSelectHospital,
  onClose,
}) {
  // Sort hospitals by straight-line distance to user's location
  const sortedHospitals = [...BENGALURU_HOSPITALS].map((hosp) => {
    const dLat = (hosp.lat - userLocation.lat) * 110.57;
    const dLon = (hosp.lon - userLocation.lon) * (111.32 * Math.cos((userLocation.lat * Math.PI) / 180));
    const distKm = Math.sqrt(dLat * dLat + dLon * dLon);
    const estTimeMins = Math.round((distKm / 35) * 60) + 2;
    return { ...hosp, distKm: distKm.toFixed(1), estTimeMins };
  }).sort((a, b) => parseFloat(a.distKm) - parseFloat(b.distKm));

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
          maxWidth: 520,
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
            background: "#d93025",
            color: "#ffffff",
            padding: "16px 20px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <HeartPulse size={26} color="#ffffff" />
            <div>
              <b style={{ fontSize: 18 }}>Emergency Medical Services</b>
              <div style={{ fontSize: 12, opacity: 0.9 }}>
                Closest hospitals sorted by your GPS location • No typing needed
              </div>
            </div>
          </div>
          <button
            onClick={onClose}
            style={{
              background: "rgba(255,255,255,0.2)",
              border: "none",
              color: "#ffffff",
              padding: 6,
              borderRadius: "50%",
              cursor: "pointer",
            }}
          >
            <X size={20} />
          </button>
        </div>

        {/* Quick Emergency Call Bar */}
        <div
          style={{
            background: "var(--g-red-subtle)",
            padding: "12px 20px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            borderBottom: "1px solid var(--border-color)",
          }}
        >
          <div>
            <b style={{ color: "#d93025", fontSize: 15 }}>Karnataka Emergency: 108 / 112</b>
            <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
              Free 24/7 Ambulance & Disaster Helpline
            </div>
          </div>
          <a
            href="tel:108"
            className="btn-danger"
            style={{ height: 36, textDecoration: "none", fontSize: 13 }}
          >
            <Phone size={14} /> Call 108
          </a>
        </div>

        {/* List of Closest Hospitals */}
        <div style={{ padding: "16px 20px", overflowY: "auto", flex: 1, display: "flex", flexDirection: "column", gap: 12 }}>
          {sortedHospitals.map((hosp) => (
            <div
              key={hosp.id}
              style={{
                border: "1px solid var(--border-color)",
                borderRadius: 12,
                padding: 14,
                background: "var(--bg-elevated)",
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                <div>
                  <b style={{ fontSize: 15, color: "var(--text-primary)" }}>{hosp.name}</b>
                  <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                    {hosp.type} • {hosp.beds} Beds
                  </div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <b style={{ color: "var(--g-blue)", fontSize: 15 }}>{hosp.distKm} km</b>
                  <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                    ~{hosp.estTimeMins} mins
                  </div>
                </div>
              </div>

              <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                <button
                  className="btn-primary"
                  style={{ flex: 1, height: 36, fontSize: 13 }}
                  onClick={() => {
                    onSelectHospital(hosp);
                    onClose();
                  }}
                >
                  <Navigation size={14} />
                  Safe Route to Hospital
                </button>
                <a
                  href={`tel:${hosp.phone}`}
                  className="btn-outline"
                  style={{ height: 36, textDecoration: "none", display: "inline-flex", alignItems: "center", gap: 4, fontSize: 13 }}
                >
                  <Phone size={14} /> Call
                </a>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

