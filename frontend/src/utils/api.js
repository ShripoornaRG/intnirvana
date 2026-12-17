// Backend API client for NIRVANA 2.0 (FastAPI on localhost:8000)
const API_BASE = "http://localhost:8000/api/v1";

async function requestJson(path, options = {}, timeoutMs = 4500) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const headers = {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    };
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal: controller.signal,
      headers,
    });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchSafeRoutes({
  origin,
  destination,
  vehicleType = "car",
  rainMm = 100,
  antecedentMm = 35,
  maxFailureProb = 0.05,
  cvarWeight = 0.35,
}) {
  return requestJson("/network/safe-route", {
    method: "POST",
    body: JSON.stringify({
      origin: { lat: origin.lat, lon: origin.lon },
      destination: { lat: destination.lat, lon: destination.lon },
      vehicle_type: vehicleType,
      rain_24h_mm: rainMm,
      antecedent_3day_mm: antecedentMm,
      max_failure_prob: maxFailureProb,
      cvar_weight: cvarWeight,
      bayesian_fusion: false,
    }),
  }, 12000);
}

export async function fetchLiveWeather() {
  return requestJson("/live/rainfall", {}, 5000);
}

export async function fetchHydrologyPoint({ lat, lon, rainMm = 100, vehicleType = "car" }) {
  return requestJson(
    `/risk/hydrology-depth?lat=${lat}&lon=${lon}&rain_24h_mm=${rainMm}&vehicle_type=${vehicleType}`,
    {},
    15000
  );
}

export async function fetchThresholdsLayer() {
  return requestJson("/threshold/layer", {}, 15000);
}

export async function fetchDrainageLayer(limit = 800) {
  return requestJson(`/drainage/layer?limit=${limit}`, {}, 10000);
}

export async function fetchDrainageHealth() {
  return requestJson("/drainage/health", {}, 4000);
}

export async function fetchCityHydrology({ rainMm = 100, vehicleType = "car" } = {}) {
  return requestJson(
    `/risk/hydrology-depth?rain_24h_mm=${rainMm}&vehicle_type=${vehicleType}`,
    {},
    10000
  );
}

export async function fetchLiveAlerts() {
  return requestJson("/live/alerts", {}, 5000);
}

export async function submitFieldReport({ lat, lon, depthCm, rainMm = 100, notes = "" }) {
  return requestJson("/reports/submit", {
    method: "POST",
    body: JSON.stringify({
      lat,
      lon,
      depth_cm: depthCm,
      rain_24h_mm: rainMm,
      reporter_type: "citizen",
      notes,
    }),
  });
}

export async function verifyFieldReport(reportId, action = "confirm") {
  return requestJson(`/reports/${reportId}/verify`, {
    method: "POST",
    body: JSON.stringify({
      action,
      verifier_type: "citizen",
    }),
  });
}

export async function fetchLiveReports() {
  return requestJson("/reports/live?limit=50");
}

export async function fetchBenchmarkComparison({
  origin,
  destination,
  vehicleType = "car",
  maxFailureProb = 0.05,
}) {
  return requestJson(
    "/network/compare-methods",
    {
      method: "POST",
      body: JSON.stringify({
        origin: { lat: origin.lat, lon: origin.lon },
        destination: { lat: destination.lat, lon: destination.lon },
        vehicle_type: vehicleType,
        rain_scenarios_mm: [50, 100, 150, 200],
        max_failure_prob: maxFailureProb,
      }),
    },
    25000
  );
}

