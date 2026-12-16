import React, { useState } from "react";
import { Search, Navigation, Moon, Sun, CloudRain } from "lucide-react";
import { BENGALURU_HUBS } from "../data/bengaluruData";

export default function SearchBar({
  onSelectHub,
  onOpenDirections,
  theme,
  onToggleTheme,
  weather,
}) {
  const [query, setQuery] = useState("");
  const [showDropdown, setShowDropdown] = useState(false);

  const filteredHubs = query.trim()
    ? BENGALURU_HUBS.filter((h) =>
        h.name.toLowerCase().includes(query.toLowerCase())
      ).slice(0, 5)
    : [];

  const handleSelect = (hub) => {
    setQuery(hub.name);
    setShowDropdown(false);
    if (onSelectHub) onSelectHub(hub);
  };

  return (
    <div className="gmaps-topbar">
      {/* Search Pill */}
      <div style={{ position: "relative" }}>
        <div className="search-pill">
          <Search size={20} color="var(--text-secondary)" />
          <input
            type="text"
            placeholder="Search Bengaluru destinations..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setShowDropdown(true);
            }}
            onFocus={() => setShowDropdown(true)}
          />
          {query && (
            <button
              className="search-action-btn"
              onClick={() => {
                setQuery("");
                setShowDropdown(false);
              }}
            >
              ✕
            </button>
          )}
          <button
            className="search-action-btn"
            title="Directions / Route Planner"
            onClick={onOpenDirections}
            style={{ color: "var(--g-blue)" }}
          >
            <Navigation size={22} fill="currentColor" />
          </button>
        </div>

        {/* Autocomplete Dropdown */}
        {showDropdown && filteredHubs.length > 0 && (
          <div
            className="floating-card"
            style={{
              position: "absolute",
              top: 54,
              left: 0,
              width: "100%",
              maxHeight: 240,
              overflowY: "auto",
              zIndex: 1005,
              padding: "6px 0",
            }}
          >
            {filteredHubs.map((hub) => (
              <div
                key={hub.id}
                onClick={() => handleSelect(hub)}
                style={{
                  padding: "10px 16px",
                  cursor: "pointer",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  fontSize: 14,
                  borderBottom: "1px solid var(--border-color)",
                }}
                onMouseEnter={(e) => (e.currentTarget.style.background = "var(--bg-elevated)")}
                onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
              >
                <div>
                  <b>{hub.name}</b>
                  <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                    Bengaluru Urban
                  </div>
                </div>
                {hub.floodProne && (
                  <span
                    style={{
                      background: "var(--g-red-subtle)",
                      color: "var(--g-red)",
                      padding: "2px 8px",
                      borderRadius: 10,
                      fontSize: 11,
                      fontWeight: 600,
                    }}
                  >
                    Flood Hotspot
                  </span>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Live Weather Pill */}
      {weather && (
        <div className="weather-widget" title="Live Bengaluru Rain & Weather Monitor">
          <CloudRain size={16} color="#1a73e8" />
          <span>{weather.temp}°C</span>
          <span style={{ color: "var(--text-muted)" }}>•</span>
          <span style={{ color: weather.rainChance > 50 ? "var(--g-red)" : "inherit", fontWeight: 600 }}>
            {weather.summary}
          </span>
        </div>
      )}

      {/* Theme Toggle Button */}
      <button
        className="fab"
        onClick={onToggleTheme}
        title={theme === "dark" ? "Switch to Light Mode" : "Switch to Dark Navigation Mode"}
        style={{ width: 40, height: 40 }}
      >
        {theme === "dark" ? <Sun size={20} color="#fdd663" /> : <Moon size={20} color="#5f6368" />}
      </button>
    </div>
  );
}

