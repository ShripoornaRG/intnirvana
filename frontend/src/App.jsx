import React, { useState, useEffect, useCallback } from "react";
import "./App.css";
import MapComponent from "./components/MapComponent";
import NavigationOverlay from "./components/NavigationOverlay";
import EmergencyModal from "./components/EmergencyModal";
import IncidentReportModal from "./components/IncidentReportModal";
import LayersModal from "./components/LayersModal";
import AnalyticsPanel from "./components/AnalyticsPanel";
import {
  BENGALURU_HUBS,
  INITIAL_USER_REPORTS,
  CITY_BOUNDS,
} from "./data/bengaluruData";
import {
  computeRoutes,
  findNearestHub,
  calculateBearing,
  VEHICLE_LABELS,
} from "./utils/routing";
import { fetchLiveWeather } from "./utils/api";
import {
  ArrowUpDown,
  Activity,
  AlertTriangle,
  CloudRain,
  Crosshair,
  Eye,
  HeartPulse,
  Layers,
  Moon,
  Radio,
  Shield,
  ShieldCheck,
  Sun,
} from "lucide-react";

export default function App() {
  const [theme, setTheme] = useState("light");
  const [userLocation, setUserLocation] = useState({ lat: 12.9172, lon: 77.6229 });
  const [gpsStatus, setGpsStatus] = useState("My Location");

  // Exact Start & Drop Coordinates
  const [startPoint, setStartPoint] = useState({
    lat: 12.9172,
    lon: 77.6229,
    label: "My Location",
  });
  const [endPoint, setEndPoint] = useState({
    lat: 12.9260,
    lon: 77.6760,
    label: "Bellandur Ecospace ORR",
  });
  const [dropQuery, setDropQuery] = useState("");
  const [showDropList, setShowDropList] = useState(false);

  // Module A & C Parameters
  const [vehicleType, setVehicleType] = useState("car");
  const [rainMm, setRainMm] = useState(100);
  const [liveRainMm, setLiveRainMm] = useState(0);
  const [maxFailureProb, setMaxFailureProb] = useState(0.05);
  const [cvarWeight, setCvarWeight] = useState(0.35);

  const [routes, setRoutes] = useState(null);
  const [selectedRouteType, setSelectedRouteType] = useState("safe");
  const [navigationActive, setNavigationActive] = useState(false);
  const [navMode, setNavMode] = useState("preview");
  const [isRerouted, setIsRerouted] = useState(false);

  // Live Navigation State
  const [navCoordIndex, setNavCoordIndex] = useState(0);
  const [isPaused, setIsPaused] = useState(false);
  const [simSpeed, setSimSpeed] = useState(1);

  // Modals & Drawers
  const [showEmergency, setShowEmergency] = useState(false);
  const [showIncidentModal, setShowIncidentModal] = useState(false);
  const [showLayersModal, setShowLayersModal] = useState(false);
  const [showAnalytics, setShowAnalytics] = useState(false);

  const [visibleLayers, setVisibleLayers] = useState({
    waterDepth: false,
    drainage: false,
    thresholds: false,
    hotspots: true,
    hospitals: true,
    incidents: true,
    lakes: true,
  });

  const [incidents, setIncidents] = useState(INITIAL_USER_REPORTS);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  // Fetch live Open-Meteo rainfall on mount
  useEffect(() => {
    fetchLiveWeather().then((data) => {
      if (data && typeof data.today_rain_mm === "number") {
        setLiveRainMm(Math.round(data.today_rain_mm));
      }
    });
  }, []);

  // Recompute routes whenever parameters change
  useEffect(() => {
    let mounted = true;
    computeRoutes(startPoint, endPoint, incidents, {
      vehicleType,
      rainMm,
      maxFailureProb,
      cvarWeight,
    }).then((res) => {
      if (mounted && res) setRoutes(res);
    });
    return () => {
      mounted = false;
    };
  }, [startPoint, endPoint, incidents, vehicleType, rainMm, maxFailureProb, cvarWeight]);

  // Browser Geolocation
  const requestCurrentLocation = useCallback(() => {
    if (!navigator.geolocation) return;
    setGpsStatus("Locating...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const { latitude: lat, longitude: lon } = pos.coords;
        if (
          lat >= CITY_BOUNDS.latMin &&
          lat <= CITY_BOUNDS.latMax &&
          lon >= CITY_BOUNDS.lonMin &&
          lon <= CITY_BOUNDS.lonMax
        ) {
          setUserLocation({ lat, lon });
          setStartPoint({ lat, lon, label: "My Location" });
          setGpsStatus("GPS Active");
        } else {
          setGpsStatus("Bengaluru GPS");
        }
      },
      () => setGpsStatus("Bengaluru GPS"),
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }, []);

  useEffect(() => {
    requestCurrentLocation();
  }, [requestCurrentLocation]);

  const activeRoute =
    selectedRouteType === "safe"
      ? routes?.safeRoute
      : selectedRouteType === "balanced"
      ? routes?.balancedRoute || routes?.safeRoute
      : routes?.standardRoute;
  const alternativeRoute =
    selectedRouteType === "standard" ? routes?.safeRoute : routes?.standardRoute;

  // Live GPS Watcher
  useEffect(() => {
    if (!navigationActive || navMode !== "live_gps" || !navigator.geolocation) return;
    const watchId = navigator.geolocation.watchPosition(
      (pos) => setUserLocation({ lat: pos.coords.latitude, lon: pos.coords.longitude }),
      () => {},
      { enableHighAccuracy: true, maximumAge: 2000, timeout: 5000 }
    );
    return () => navigator.geolocation.clearWatch(watchId);
  }, [navigationActive, navMode]);

  // Preview Drive Loop
  useEffect(() => {
    if (!navigationActive || navMode !== "preview" || isPaused || !activeRoute?.coordinates) return;
    const coords = activeRoute.coordinates;
    if (coords.length < 2) return;
    const intervalMs = Math.max(90, Math.round(280 / simSpeed));
    const timer = setInterval(() => {
      setNavCoordIndex((prev) => (prev + 1 >= coords.length ? prev : prev + 1));
    }, intervalMs);
    return () => clearInterval(timer);
  }, [navigationActive, navMode, isPaused, simSpeed, activeRoute]);

  const coords = activeRoute?.coordinates || [];
  let currCoord, nextCoord, heading, currentStep, distToNextStep, remainingKm, remainingMins, speed;
  if (navMode === "live_gps") {
    currCoord = [userLocation.lat, userLocation.lon];
    nextCoord = coords[1] || coords[coords.length - 1] || currCoord;
    heading = calculateBearing(currCoord[0], currCoord[1], nextCoord[0], nextCoord[1]);
    currentStep = activeRoute?.steps?.[0] || null;
    distToNextStep = currentStep?.distM || 300;
    remainingKm = activeRoute?.distanceKm || "0";
    remainingMins = activeRoute?.durationMins || 0;
    speed = 0;
  } else {
    const idx = Math.min(navCoordIndex, Math.max(0, coords.length - 1));
    currCoord = coords[idx] || [userLocation.lat, userLocation.lon];
    nextCoord = coords[Math.min(idx + 1, Math.max(0, coords.length - 1))] || currCoord;
    heading = calculateBearing(currCoord[0], currCoord[1], nextCoord[0], nextCoord[1]);
    const totalSteps = activeRoute?.steps?.length || 1;
    const ratio = coords.length > 1 ? idx / (coords.length - 1) : 0;
    const sIdx = Math.min(Math.floor(ratio * totalSteps), totalSteps - 1);
    currentStep = activeRoute?.steps?.[sIdx] || null;
    remainingKm = Math.max(0, parseFloat(activeRoute?.distanceKm || "10") * (1 - ratio)).toFixed(1);
    remainingMins = Math.max(1, Math.round((activeRoute?.durationMins || 20) * (1 - ratio)));
    distToNextStep = currentStep
      ? Math.max(25, Math.round((currentStep.distM || 400) * (1 - (ratio * totalSteps - sIdx))))
      : 200;
    speed = Math.round(38 * simSpeed);
  }

  const navLocation = {
    position: currCoord,
    heading,
    speed,
    currentStep,
    distToNextStep,
    remainingKm,
    remainingMins,
  };

  const handleStartNavigation = useCallback((mode = "preview") => {
    setNavMode(mode);
    setNavCoordIndex(0);
    setIsPaused(false);
    setNavigationActive(true);
    setShowAnalytics(false);
  }, []);

  const handleSetDropLocation = useCallback((latlng) => {
    setEndPoint({
      lat: latlng.lat,
      lon: latlng.lng,
      label: `Drop (${latlng.lat.toFixed(3)}, ${latlng.lng.toFixed(3)})`,
    });
  }, []);

  const handleSetStartLocation = useCallback((latlng) => {
    setStartPoint({
      lat: latlng.lat,
      lon: latlng.lng,
      label: `Start (${latlng.lat.toFixed(3)}, ${latlng.lng.toFixed(3)})`,
    });
    setUserLocation({ lat: latlng.lat, lon: latlng.lng });
  }, []);

  const handleSelectHospital = useCallback(
    (hosp) => {
      setStartPoint({ lat: userLocation.lat, lon: userLocation.lon, label: "My Location" });
      setEndPoint({ lat: hosp.lat, lon: hosp.lon, label: hosp.name });
      setSelectedRouteType("safe");
      setShowEmergency(false);
      handleStartNavigation("preview");
    },
    [userLocation, handleStartNavigation]
  );

  const handleTriggerReroute = useCallback(async () => {
    setIsRerouted(true);
    const newHazard = {
      id: `hazard-${Date.now()}`,
      type: "flood",
      title: "Flash Flood (>2.5 ft) Blockage Ahead",
      locationName: "Silk Board Underpass Hazard",
      lat: 12.9172,
      lon: 77.6229,
      reportedAt: "Just now",
      upvotes: 36,
      status: "Immediate Hazard",
      severity: "Critical",
      blocksRoad: true,
    };
    const updated = [newHazard, ...incidents];
    setIncidents(updated);
    const res = await computeRoutes(startPoint, endPoint, updated, {
      vehicleType,
      rainMm,
      maxFailureProb,
      cvarWeight,
    });
    if (res) {
      setRoutes(res);
      setSelectedRouteType("safe");
    }
  }, [incidents, startPoint, endPoint, vehicleType, rainMm, maxFailureProb, cvarWeight]);

  const filteredHubs = dropQuery.trim()
    ? BENGALURU_HUBS.filter((h) => h.name.toLowerCase().includes(dropQuery.toLowerCase())).slice(0, 6)
    : [];

  return (
    <div className="app-container" data-theme={theme}>
      {/* Fullscreen Map */}
      <MapComponent
        theme={theme}
        userLocation={userLocation}
        activeRoute={activeRoute}
        alternativeRoute={alternativeRoute}
        visibleLayers={visibleLayers}
        incidents={incidents}
        vehicleType={vehicleType}
        rainMm={rainMm}
        onSelectHospital={handleSelectHospital}
        onSetStartLocation={handleSetStartLocation}
        onSetDropLocation={handleSetDropLocation}
        onUpvoteIncident={(id) =>
          setIncidents((prev) =>
            prev.map((inc) =>
              inc.id === id
                ? { ...inc, upvotes: inc.upvotes + 1, credibilityScore: Math.min(0.99, (inc.credibilityScore ?? 0.65) + 0.08) }
                : inc
            )
          )
        }
        navigationActive={navigationActive}
        navLocation={navLocation}
      />

      {/* Left Glassmorphic Command Deck */}
      {!navigationActive && (
        <aside className="command-deck">
          <div className="deck-header">
            <div>
              <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span style={{ fontWeight: 700, fontSize: 15, letterSpacing: "-0.02em" }}>
                  NIRVANA 2.0
                </span>
                <span
                  className="mono"
                  style={{
                    fontSize: 10,
                    fontWeight: 600,
                    padding: "2px 6px",
                    borderRadius: 6,
                    background: "var(--g-blue-subtle)",
                    color: "var(--g-blue)",
                  }}
                >
                  SCS-CN + CVaR
                </span>
              </div>
              <div style={{ fontSize: 11, color: "var(--text-secondary)", marginTop: 2 }}>
                Bengaluru Stochastic Flood Navigation
              </div>
            </div>

            <button
              className="search-action-btn"
              onClick={() => setTheme(theme === "light" ? "dark" : "light")}
              title="Toggle Theme"
            >
              {theme === "dark" ? <Sun size={18} color="#fbbf24" /> : <Moon size={18} />}
            </button>
          </div>

          <div className="deck-body">
            {/* Origin & Destination */}
            <div
              style={{
                background: "var(--bg-elevated)",
                padding: 10,
                borderRadius: 12,
                border: "1px solid var(--border-color)",
                display: "flex",
                flexDirection: "column",
                gap: 8,
                position: "relative",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ width: 9, height: 9, borderRadius: "50%", background: "#059669", flexShrink: 0 }} />
                <span style={{ fontSize: 13, fontWeight: 600, flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {startPoint.label}
                </span>
                <button
                  onClick={requestCurrentLocation}
                  className="chip"
                  style={{ height: 24, fontSize: 11, padding: "0 8px" }}
                  title="Use live GPS"
                >
                  <Crosshair size={11} /> {gpsStatus}
                </button>
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ width: 9, height: 9, borderRadius: "50%", background: "#dc2626", flexShrink: 0 }} />
                <input
                  type="text"
                  placeholder={endPoint.label}
                  value={dropQuery}
                  onChange={(e) => {
                    setDropQuery(e.target.value);
                    setShowDropList(true);
                  }}
                  onFocus={() => setShowDropList(true)}
                  style={{
                    flex: 1,
                    border: "none",
                    outline: "none",
                    background: "transparent",
                    color: "var(--text-primary)",
                    fontSize: 13,
                    fontWeight: 500,
                  }}
                />
                <button
                  onClick={() => {
                    const t = startPoint;
                    setStartPoint(endPoint);
                    setEndPoint(t);
                  }}
                  className="search-action-btn"
                  style={{ padding: 4 }}
                  title="Swap"
                >
                  <ArrowUpDown size={14} />
                </button>
              </div>

              {showDropList && filteredHubs.length > 0 && (
                <div
                  className="floating-card"
                  style={{
                    position: "absolute",
                    top: "100%",
                    left: 0,
                    right: 0,
                    marginTop: 4,
                    zIndex: 1020,
                    maxHeight: 190,
                    overflowY: "auto",
                    padding: 4,
                  }}
                >
                  {filteredHubs.map((h) => (
                    <div
                      key={h.id}
                      onClick={() => {
                        setEndPoint({ lat: h.lat, lon: h.lon, label: h.name });
                        setDropQuery("");
                        setShowDropList(false);
                      }}
                      style={{
                        padding: "8px 10px",
                        borderRadius: 8,
                        cursor: "pointer",
                        fontSize: 12.5,
                        display: "flex",
                        justifyContent: "space-between",
                      }}
                    >
                      <span>{h.name}</span>
                      {h.floodProne && <span style={{ color: "var(--g-red)", fontSize: 11 }}>Hotspot</span>}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Vehicle Class */}
            <div>
              <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 6 }}>
                VEHICLE WADING LIMIT
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 6 }}>
                {Object.entries(VEHICLE_LABELS).map(([k, info]) => (
                  <button
                    key={k}
                    onClick={() => setVehicleType(k)}
                    className={`chip ${vehicleType === k ? "active" : ""}`}
                    style={{ height: 42, flexDirection: "column", gap: 1, padding: 4, justifyContent: "center" }}
                  >
                    <span style={{ fontSize: 12 }}>{info.icon} {info.label}</span>
                    <span className="mono" style={{ fontSize: 10, opacity: 0.75 }}>{info.safeCm}cm</span>
                  </button>
                ))}
              </div>
            </div>

            {/* Rainfall Scenario */}
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, fontWeight: 600, color: "var(--text-secondary)", marginBottom: 6 }}>
                <span>RAINFALL SCENARIO</span>
                <span className="mono" style={{ color: "var(--g-blue)" }}>
                  <CloudRain size={11} style={{ verticalAlign: "middle" }} /> Live: {liveRainMm}mm
                </span>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(5, 1fr)", gap: 5 }}>
                {[
                  { mm: liveRainMm, label: "Live" },
                  { mm: 50, label: "50mm" },
                  { mm: 100, label: "100mm" },
                  { mm: 150, label: "150mm" },
                  { mm: 200, label: "200mm" },
                ].map((r) => (
                  <button
                    key={r.label}
                    onClick={() => setRainMm(r.mm)}
                    className={`chip ${rainMm === r.mm ? "active" : ""}`}
                    style={{ justifyContent: "center", fontSize: 11, padding: 0 }}
                  >
                    {r.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Route Options */}
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ fontSize: 11, fontWeight: 600, color: "var(--text-secondary)" }}>
                STOCHASTIC ROUTE OPTIONS (α = {Math.round(maxFailureProb * 100)}%, γ = {cvarWeight})
              </div>
              {[
                { key: "safe", route: routes?.safeRoute, title: "Safest (Chance-Constrained)", Icon: ShieldCheck, color: "var(--g-green)" },
                { key: "balanced", route: routes?.balancedRoute, title: "Balanced (CVaR-95)", Icon: Shield, color: "var(--g-blue)" },
                { key: "standard", route: routes?.standardRoute, title: "Fastest (Baseline)", Icon: AlertTriangle, color: "var(--g-red)" },
              ]
                .filter((x) => x.route)
                .map(({ key, route, title, Icon, color }) => (
                  <div
                    key={key}
                    onClick={() => setSelectedRouteType(key)}
                    className={`route-card ${selectedRouteType === key ? (key === "standard" ? "selected danger" : "selected") : ""}`}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5, fontWeight: 700, color }}>
                        <Icon size={15} /> {title}
                      </div>
                      <span className="mono" style={{ fontSize: 11, fontWeight: 700, color }}>
                        Safe {route.safetyConfidencePct ?? Math.max(0, 100 - route.riskScore)}%
                      </span>
                    </div>
                    <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginTop: 4 }}>
                      <span style={{ fontSize: 19, fontWeight: 700 }}>{route.durationMins} min</span>
                      <span style={{ fontSize: 12, color: "var(--text-secondary)" }}>({route.distanceKm} km)</span>
                    </div>
                    <div className="mono" style={{ fontSize: 11, color: "var(--text-secondary)", marginTop: 3 }}>
                      Max water: {route.maxDepthCm ?? 0} cm • CVaR-95: {route.cvarMins ?? route.durationMins} min
                    </div>
                  </div>
                ))}
            </div>
          </div>

          {/* Footer CTA */}
          {activeRoute && (
            <div className="deck-footer" style={{ display: "flex", gap: 8 }}>
              <button className="btn-primary" style={{ flex: 1 }} onClick={() => handleStartNavigation("preview")}>
                <Eye size={16} /> Preview Drive
              </button>
              <button className="btn-outline" style={{ height: 42, display: "flex", alignItems: "center", gap: 6 }} onClick={() => handleStartNavigation("live_gps")}>
                <Radio size={15} color="var(--g-blue)" /> Live GPS
              </button>
            </div>
          )}
        </aside>
      )}

      {/* Top-Right Minimalist Utility Dock */}
      {!navigationActive && (
        <div className="utility-dock">
          <button className="dock-btn sos" onClick={() => setShowEmergency(true)}>
            <HeartPulse size={15} /> Emergency
          </button>
          <button className="dock-btn" onClick={() => setShowIncidentModal(true)}>
            <AlertTriangle size={15} color="var(--g-amber)" /> Report
          </button>
          <button
            className={`dock-btn ${visibleLayers.waterDepth ? "active" : ""}`}
            onClick={() => setVisibleLayers((p) => ({ ...p, waterDepth: !p.waterDepth }))}
          >
            💧 Water Depth
          </button>
          <button
            className={`dock-btn ${visibleLayers.drainage ? "active" : ""}`}
            onClick={() => setVisibleLayers((p) => ({ ...p, drainage: !p.drainage }))}
          >
            🚰 Drains
          </button>
          <button className="dock-btn" onClick={() => setShowLayersModal(!showLayersModal)}>
            <Layers size={15} /> Layers
          </button>
          <button
            className={`dock-btn ${showAnalytics ? "active" : ""}`}
            onClick={() => setShowAnalytics(!showAnalytics)}
          >
            <Activity size={15} /> Math Console
          </button>
        </div>
      )}

      {/* Active Navigation Overlay */}
      {navigationActive && (
        <NavigationOverlay
          activeRoute={activeRoute}
          navLocation={navLocation}
          navMode={navMode}
          onToggleNavMode={() => setNavMode((p) => (p === "preview" ? "live_gps" : "preview"))}
          onExitNavigation={() => {
            setNavigationActive(false);
            setIsRerouted(false);
            setNavCoordIndex(0);
          }}
          onTriggerReroute={handleTriggerReroute}
          isRerouted={isRerouted}
          isPaused={isPaused}
          onTogglePause={() => setIsPaused(!isPaused)}
          simSpeed={simSpeed}
          onChangeSimSpeed={() => {
            const speeds = [1, 2, 5];
            setSimSpeed(speeds[(speeds.indexOf(simSpeed) + 1) % speeds.length]);
          }}
          onNextStep={() => {
            if (!activeRoute?.coordinates) return;
            const jump = Math.round(activeRoute.coordinates.length / (activeRoute.steps?.length || 5));
            setNavCoordIndex((p) => Math.min(activeRoute.coordinates.length - 1, p + jump));
          }}
          onPrevStep={() => {
            if (!activeRoute?.coordinates) return;
            const jump = Math.round(activeRoute.coordinates.length / (activeRoute.steps?.length || 5));
            setNavCoordIndex((p) => Math.max(0, p - jump));
          }}
        />
      )}

      {/* Modals & Right Analytics Console */}
      {showEmergency && (
        <EmergencyModal
          userLocation={userLocation}
          onSelectHospital={handleSelectHospital}
          onClose={() => setShowEmergency(false)}
        />
      )}

      {showIncidentModal && (
        <IncidentReportModal
          userLocation={userLocation}
          incidents={incidents}
          rainMm={rainMm}
          onAddIncident={(rep) => setIncidents((p) => [rep, ...p])}
          onUpvoteIncident={(id) =>
            setIncidents((p) =>
              p.map((inc) =>
                inc.id === id
                  ? { ...inc, upvotes: inc.upvotes + 1, credibilityScore: Math.min(0.99, (inc.credibilityScore ?? 0.65) + 0.08) }
                  : inc
              )
            )
          }
          onDisputeIncident={(id) =>
            setIncidents((p) =>
              p.map((inc) =>
                inc.id === id
                  ? { ...inc, disputes: (inc.disputes || 0) + 1, credibilityScore: Math.max(0.15, (inc.credibilityScore ?? 0.65) - 0.14) }
                  : inc
              )
            )
          }
          onClose={() => setShowIncidentModal(false)}
        />
      )}

      {showLayersModal && (
        <LayersModal
          visibleLayers={visibleLayers}
          onToggleLayer={(key) => setVisibleLayers((p) => ({ ...p, [key]: !p[key] }))}
          onClose={() => setShowLayersModal(false)}
        />
      )}

      {showAnalytics && !navigationActive && (
        <AnalyticsPanel
          startPoint={startPoint}
          endPoint={endPoint}
          vehicleType={vehicleType}
          rainMm={rainMm}
          maxFailureProb={maxFailureProb}
          onChangeMaxFailureProb={setMaxFailureProb}
          cvarWeight={cvarWeight}
          onChangeCvarWeight={setCvarWeight}
          routes={routes}
          selectedRouteType={selectedRouteType}
          onClose={() => setShowAnalytics(false)}
        />
      )}
    </div>
  );
}
