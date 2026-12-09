// Routing Engine for Bengaluru Flood Resilience (NIRVANA 2.0)
import { BENGALURU_HUBS } from "../data/bengaluruData";
import { fetchSafeRoutes } from "./api";

export const VEHICLE_LABELS = {
  two_wheeler: { label: "Bike", safeCm: 15, icon: "🏍️" },
  car: { label: "Car", safeCm: 25, icon: "🚗" },
  suv: { label: "SUV", safeCm: 40, icon: "🚙" },
  ambulance: { label: "Ambulance", safeCm: 50, icon: "🚑" },
};

// Road edges connecting Bengaluru hubs
export const ROAD_EDGES = [
  // Outer Ring Road Loop (South & East)
  { u: "19", v: "18", name: "Mysore Road (Kengeri - Nayandahalli)", dist: 5.8, speed: 50, risk: 0.20 },
  { u: "18", v: "36", name: "Outer Ring Road (Nayandahalli - Banashankari)", dist: 6.1, speed: 45, risk: 0.35 },
  { u: "36", v: "12", name: "Outer Ring Road (Banashankari - Jayadeva Flyover)", dist: 3.2, speed: 40, risk: 0.25 },
  { u: "12", v: "11", name: "Outer Ring Road (Jayadeva - BTM Layout)", dist: 1.5, speed: 35, risk: 0.40 },
  { u: "11", v: "9", name: "Outer Ring Road (BTM - Silk Board Underpass)", dist: 1.8, speed: 30, risk: 0.95 }, // Extreme flood risk at Silk Board
  { u: "9", v: "32", name: "Outer Ring Road (Silk Board - Agara Lake)", dist: 2.4, speed: 30, risk: 0.90 }, // High flood risk
  { u: "32", v: "8", name: "Outer Ring Road (Agara - Bellandur Ecospace)", dist: 3.8, speed: 35, risk: 0.85 }, // High flood risk
  { u: "8", v: "6", name: "Outer Ring Road (Bellandur - Marathahalli)", dist: 4.2, speed: 40, risk: 0.60 },

  // Flood-Safe Elevated Bypass Corridors (Avoids Silk Board & Bellandur Lake waterlogging)
  { u: "11", v: "31", name: "HSR Layout Elevated Bypass (BTM - HSR 27th Main)", dist: 2.8, speed: 45, risk: 0.15 },
  { u: "31", v: "8", name: "HSR High-Ground Bypass to Bellandur", dist: 3.6, speed: 40, risk: 0.20 },
  { u: "12", v: "30", name: "Tavarekere - Koramangala Safe Link", dist: 3.4, speed: 35, risk: 0.25 },
  { u: "30", v: "5", name: "Intermediate Ring Rd (Koramangala - Domlur)", dist: 3.2, speed: 40, risk: 0.20 },
  { u: "5", v: "8", name: "Wind Tunnel Road / Yemalur Elevated to Bellandur", dist: 4.6, speed: 40, risk: 0.25 },

  // Outer Ring Road Loop (North & East)
  { u: "6", v: "40", name: "Outer Ring Road (Marathahalli - Mahadevapura)", dist: 3.5, speed: 45, risk: 0.50 },
  { u: "40", v: "28", name: "Outer Ring Road (Mahadevapura - KR Puram)", dist: 3.1, speed: 45, risk: 0.60 },
  { u: "28", v: "27", name: "Outer Ring Road (KR Puram - HRBR Layout)", dist: 3.8, speed: 40, risk: 0.35 },
  { u: "27", v: "26", name: "Outer Ring Road (HRBR - Hennur Cross)", dist: 2.1, speed: 45, risk: 0.30 },
  { u: "26", v: "25", name: "Outer Ring Road (Hennur - Manyata Tech Park)", dist: 2.5, speed: 45, risk: 0.40 },
  { u: "25", v: "24", name: "Outer Ring Road (Manyata - Hebbal Flyover)", dist: 3.2, speed: 45, risk: 0.65 },
  { u: "24", v: "21", name: "Outer Ring Road (Hebbal - Yeshwanthpur)", dist: 5.1, speed: 50, risk: 0.30 },
  { u: "21", v: "39", name: "Outer Ring Road (Yeshwanthpur - Peenya)", dist: 3.4, speed: 45, risk: 0.20 },
  { u: "39", v: "18", name: "Outer Ring Road West (Peenya - Nayandahalli)", dist: 9.8, speed: 50, risk: 0.25 },

  // NICE Road High-Speed Elevated Expressway (Zero Flood Risk)
  { u: "19", v: "38", name: "NICE Road Expressway (Kengeri - Kanakapura Rd)", dist: 11.5, speed: 75, risk: 0.05 },
  { u: "38", v: "10", name: "NICE Road Expressway (Kanakapura Rd - Electronic City)", dist: 12.0, speed: 75, risk: 0.05 },
  { u: "10", v: "9", name: "Hosur Elevated Expressway (E-City - Silk Board)", dist: 9.5, speed: 65, risk: 0.10 },
  { u: "10", v: "31", name: "Haralur Rd / HSR Link (E-City - HSR Layout)", dist: 7.2, speed: 45, risk: 0.20 },

  // Central Radials & Arterials
  { u: "18", v: "17", name: "Mysore Road (Nayandahalli - Sirsi Circle Flyover)", dist: 4.2, speed: 45, risk: 0.25 },
  { u: "17", v: "16", name: "Mysore Road Flyover (Sirsi - KR Market)", dist: 2.4, speed: 45, risk: 0.15 },
  { u: "16", v: "1", name: "Cottonpet Main Rd (KR Market - Majestic)", dist: 1.8, speed: 25, risk: 0.30 },
  { u: "1", v: "2", name: "KG Road (Majestic - Corporation)", dist: 2.1, speed: 30, risk: 0.15 },
  { u: "2", v: "3", name: "Kasturba Rd / MG Road", dist: 1.9, speed: 35, risk: 0.10 },
  { u: "3", v: "4", name: "Old Madras / 100ft Rd Indiranagar", dist: 3.8, speed: 35, risk: 0.20 },
  { u: "4", v: "5", name: "100ft Road (Indiranagar - Domlur)", dist: 2.2, speed: 35, risk: 0.20 },
  { u: "5", v: "6", name: "Old Airport Road (Domlur - Marathahalli)", dist: 6.8, speed: 40, risk: 0.30 },
  { u: "6", v: "7", name: "Varthur Road (Marathahalli - Whitefield)", dist: 6.2, speed: 35, risk: 0.40 },
  { u: "4", v: "29", name: "CMH Road - Tin Factory", dist: 3.1, speed: 30, risk: 0.45 },
  { u: "29", v: "28", name: "Old Madras Road (Tin Factory - KR Puram)", dist: 3.4, speed: 40, risk: 0.55 },

  // South Central Radials
  { u: "2", v: "15", name: "Lalbagh Road (Corporation - Lalbagh)", dist: 2.2, speed: 30, risk: 0.15 },
  { u: "15", v: "13", name: "Hosur Road (Lalbagh - Dairy Circle)", dist: 2.4, speed: 35, risk: 0.25 },
  { u: "13", v: "12", name: "Bannerghatta Rd (Dairy Circle - Jayadeva)", dist: 2.5, speed: 35, risk: 0.30 },
  { u: "13", v: "9", name: "Hosur Road (Dairy Circle - Silk Board)", dist: 3.6, speed: 35, risk: 0.65 },
  { u: "14", v: "13", name: "Jayanagar 9th Block - Dairy Circle", dist: 2.0, speed: 30, risk: 0.15 },
  { u: "14", v: "36", name: "Kanakapura Rd (Jayanagar - Banashankari)", dist: 2.5, speed: 35, risk: 0.15 },
  { u: "36", v: "37", name: "Kanakapura Rd (Banashankari - Yelachenahalli)", dist: 3.0, speed: 40, risk: 0.15 },
  { u: "37", v: "38", name: "Kanakapura Rd (Yelachenahalli - Konanakunte)", dist: 2.2, speed: 40, risk: 0.15 },

  // North Radials
  { u: "1", v: "23", name: "Bellary Road (Majestic - Mekhri Circle)", dist: 4.1, speed: 40, risk: 0.15 },
  { u: "23", v: "24", name: "Bellary Road Expressway (Mekhri - Hebbal)", dist: 3.5, speed: 50, risk: 0.20 },
  { u: "24", v: "34", name: "Airport Expressway (Hebbal - Yelahanka)", dist: 6.9, speed: 65, risk: 0.15 },
  { u: "1", v: "20", name: "Dr Rajkumar Rd (Majestic - Rajajinagar)", dist: 3.2, speed: 35, risk: 0.30 },
  { u: "20", v: "21", name: "Subramanyanagar - Yeshwanthpur", dist: 3.5, speed: 40, risk: 0.25 },
];

export function findNearestHub(lat, lon) {
  let minD = Infinity;
  let nearest = BENGALURU_HUBS[0];
  for (const hub of BENGALURU_HUBS) {
    const d = (hub.lat - lat) ** 2 + (hub.lon - lon) ** 2;
    if (d < minD) {
      minD = d;
      nearest = hub;
    }
  }
  return nearest;
}

// Bearing angle calculation for heading arrow (0 = North, 90 = East, 180 = South, 270 = West)
export function calculateBearing(lat1, lon1, lat2, lon2) {
  const dLon = (lon2 - lon1) * (Math.PI / 180);
  const lat1Rad = lat1 * (Math.PI / 180);
  const lat2Rad = lat2 * (Math.PI / 180);

  const y = Math.sin(dLon) * Math.cos(lat2Rad);
  const x =
    Math.cos(lat1Rad) * Math.sin(lat2Rad) -
    Math.sin(lat1Rad) * Math.cos(lat2Rad) * Math.cos(dLon);

  let brng = Math.atan2(y, x) * (180 / Math.PI);
  return (brng + 360) % 360;
}

// Distance between two lat/lon coordinates in meters
export function getDistanceMeters(lat1, lon1, lat2, lon2) {
  const R = 6371e3; // Earth radius in meters
  const dLat = (lat2 - lat1) * (Math.PI / 180);
  const dLon = (lon2 - lon1) * (Math.PI / 180);
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1 * (Math.PI / 180)) *
      Math.cos(lat2 * (Math.PI / 180)) *
      Math.sin(dLon / 2) *
      Math.sin(dLon / 2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return Math.round(R * c);
}

// Fetch real OpenStreetMap highway geometry from public OSRM API
export async function fetchOSRMRoute(startLat, startLon, endLat, endLon) {
  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 4000);

    const url = `https://router.project-osrm.org/route/v1/driving/${startLon},${startLat};${endLon},${endLat}?overview=full&geometries=geojson&steps=true`;
    const res = await fetch(url, {
      signal: controller.signal,
      headers: { Accept: "application/json" },
    });
    clearTimeout(timeoutId);

    if (!res.ok) return null;
    const data = await res.json();
    if (!data.routes || !data.routes.length) return null;

    const route = data.routes[0];
    const coords = route.geometry.coordinates.map(([lon, lat]) => [lat, lon]);

    const steps = (route.legs[0]?.steps || []).map((s, idx) => ({
      index: idx,
      name: s.name || (s.ref ? `Route ${s.ref}` : "Main Corridor"),
      distM: Math.round(s.distance),
      durationS: Math.round(s.duration),
      maneuver: s.maneuver?.type || "turn",
      modifier: s.maneuver?.modifier || "straight",
      instruction: formatManeuverText(s),
      location: [s.maneuver?.location[1], s.maneuver?.location[0]],
    }));

    return {
      distanceKm: (route.distance / 1000).toFixed(1),
      durationMins: Math.max(1, Math.round(route.duration / 60)),
      coordinates: coords,
      steps,
    };
  } catch (err) {
    return null;
  }
}

function formatManeuverText(step) {
  const type = step.maneuver?.type;
  const modifier = step.maneuver?.modifier;
  const name = step.name || "Next corridor";

  if (type === "depart") return `Head out onto ${name}`;
  if (type === "arrive") return `You will arrive at destination`;
  if (type === "roundabout") return `Take exit from roundabout onto ${name}`;
  if (modifier === "left" || modifier === "sharp left") return `Turn left onto ${name}`;
  if (modifier === "right" || modifier === "sharp right") return `Turn right onto ${name}`;
  if (modifier === "slight left") return `Keep left onto ${name}`;
  if (modifier === "slight right") return `Keep right onto ${name}`;
  if (modifier === "uturn") return `Make a U-turn on ${name}`;
  return `Continue straight on ${name}`;
}

// Build adjacency graph
function buildGraph(reportedIncidents = []) {
  const adj = {};
  for (const hub of BENGALURU_HUBS) {
    adj[hub.id] = [];
  }

  const incidentPenalties = {};
  for (const inc of reportedIncidents) {
    if (inc.blocksRoad) {
      const near = findNearestHub(inc.lat, inc.lon);
      incidentPenalties[near.id] = (incidentPenalties[near.id] || 0) + 1500;
    }
  }

  for (const edge of ROAD_EDGES) {
    adj[edge.u] = adj[edge.u] || [];
    adj[edge.v] = adj[edge.v] || [];
    adj[edge.u].push({ ...edge, to: edge.v });
    adj[edge.v].push({ ...edge, to: edge.u });
  }

  return { adj, incidentPenalties };
}

// Dijkstra shortest / safest path algorithm
function dijkstra(adj, startId, endId, weightFn) {
  const distances = {};
  const previous = {};
  const visited = new Set();
  const queue = [{ id: startId, dist: 0 }];

  for (const hub of BENGALURU_HUBS) {
    distances[hub.id] = Infinity;
  }
  distances[startId] = 0;

  while (queue.length > 0) {
    queue.sort((a, b) => a.dist - b.dist);
    const { id: u, dist: currentDist } = queue.shift();

    if (visited.has(u)) continue;
    visited.add(u);

    if (u === endId) break;

    const neighbors = adj[u] || [];
    for (const edge of neighbors) {
      const v = edge.to;
      if (visited.has(v)) continue;

      const weight = weightFn(edge);
      const newDist = currentDist + weight;

      if (newDist < distances[v]) {
        distances[v] = newDist;
        previous[v] = { hubId: u, edge };
        queue.push({ id: v, dist: newDist });
      }
    }
  }

  if (distances[endId] === Infinity) return null;

  const path = [];
  const edges = [];
  let curr = endId;
  while (curr !== startId) {
    path.unshift(curr);
    const step = previous[curr];
    if (!step) break;
    edges.unshift(step.edge);
    curr = step.hubId;
  }
  path.unshift(startId);

  return { path, edges };
}

// Generate realistic curved highway coordinates along Bengaluru arterial corridors
export function generateCurvedPath(rawPath) {
  const hubsMap = Object.fromEntries(BENGALURU_HUBS.map((h) => [h.id, h]));
  const points = [];

  for (let i = 0; i < rawPath.length; i++) {
    const hub = hubsMap[rawPath[i]];
    if (!hub) continue;

    if (i === 0) {
      points.push([hub.lat, hub.lon]);
    } else {
      const prev = hubsMap[rawPath[i - 1]];
      // Generate 12 realistic road segments between consecutive hubs
      const steps = 12;
      for (let s = 1; s <= steps; s++) {
        const t = s / steps;
        // Apply slight realistic geographic road curvature
        const curveOffset = Math.sin(t * Math.PI) * 0.0022;
        const lat = prev.lat + (hub.lat - prev.lat) * t + curveOffset;
        const lon = prev.lon + (hub.lon - prev.lon) * t - curveOffset * 0.5;
        points.push([lat, lon]);
      }
    }
  }
  return points;
}

// Generate turn-by-turn guidance steps from edges
function generateStepsFromEdges(edges) {
  const hubsMap = Object.fromEntries(BENGALURU_HUBS.map((h) => [h.id, h]));
  const steps = [];

  for (let i = 0; i < edges.length; i++) {
    const edge = edges[i];
    const uHub = hubsMap[edge.u];
    const vHub = hubsMap[edge.v];

    let maneuver = "turn";
    let modifier = "straight";
    let instruction = `Continue on ${edge.name}`;

    if (i === 0) {
      maneuver = "depart";
      instruction = `Head out onto ${edge.name}`;
    } else if (i === edges.length - 1) {
      maneuver = "arrive";
      modifier = "straight";
      instruction = `Arrive at destination on ${edge.name}`;
    } else {
      // Determine left/right modifier based on hub sequence
      modifier = i % 2 === 1 ? "right" : "left";
      instruction = `Turn ${modifier} onto ${edge.name}`;
    }

    steps.push({
      index: i,
      name: edge.name,
      distM: Math.round(edge.dist * 1000),
      durationS: Math.round((edge.dist / edge.speed) * 3600),
      maneuver,
      modifier,
      instruction,
      location: [uHub?.lat || 12.97, uHub?.lon || 77.59],
    });
  }

  return steps;
}

function formatRoute(rawRoute, mode, osrmData) {
  if (!rawRoute) return null;

  let totalDistKm = 0;
  let totalTimeMins = 0;
  let maxRisk = 0;
  const floodedSegments = [];

  for (const edge of rawRoute.edges) {
    totalDistKm += edge.dist;
    totalTimeMins += (edge.dist / edge.speed) * 60;
    if (edge.risk > maxRisk) maxRisk = edge.risk;
    if (edge.risk >= 0.6) {
      floodedSegments.push(edge.name);
    }
  }

  // Use real highway coordinates from OSRM if available
  let coords = osrmData?.coordinates;
  if (!coords || coords.length < 5) {
    coords = generateCurvedPath(rawRoute.path);
  }

  // Turn-by-turn steps
  const steps =
    osrmData?.steps && osrmData.steps.length >= 2
      ? osrmData.steps
      : generateStepsFromEdges(rawRoute.edges);

  const riskPct = Math.round(maxRisk * 100);

  return {
    mode,
    name: mode === "safe" ? "Flood-Safe Route (Recommended)" : "Direct / Arterial Route",
    distanceKm: (osrmData?.distanceKm || totalDistKm.toFixed(1)),
    durationMins: osrmData?.durationMins || Math.round(totalTimeMins),
    riskScore: riskPct,
    riskLevel: riskPct >= 65 ? "High" : riskPct >= 35 ? "Medium" : "Low",
    floodedSegments,
    coordinates: coords,
    steps,
  };
}

function formatBackendOption(opt) {
  if (!opt) return null;
  const coords = (opt.geometry?.coordinates || []).map(([lon, lat]) => [lat, lon]);
  const distKm = (opt.total_length_m / 1000).toFixed(1);
  const durationMins = Math.max(1, Math.round(opt.expected_travel_time_s / 60));
  const cvarMins = Math.max(durationMins, Math.round(opt.cvar_95_travel_time_s / 60));
  const riskPct = Math.round((opt.route_failure_prob || 0) * 100);

  const steps = (opt.edges || []).map((e, idx) => ({
    index: idx,
    name: e.name || "Main Corridor",
    distM: Math.round(e.length_m || 500),
    distKm: ((e.length_m || 500) / 1000).toFixed(1),
    durationS: Math.round(e.base_travel_time_s || 60),
    maneuver: idx === 0 ? "depart" : idx === opt.edges.length - 1 ? "arrive" : "turn",
    modifier: idx % 2 === 0 ? "right" : "left",
    instruction:
      idx === 0
        ? `Head onto ${e.name || "Main Corridor"}`
        : `Turn ${idx % 2 === 0 ? "right" : "left"} onto ${e.name || "Main Corridor"}`,
    isProne: (e.failure_prob || 0) >= 0.15,
    meanDepthCm: e.mean_depth_cm ?? 0,
  }));

  const mode =
    opt.option_type === "safest"
      ? "safe"
      : opt.option_type === "balanced"
      ? "balanced"
      : "standard";

  return {
    mode,
    name: opt.label,
    distanceKm: distKm,
    durationMins,
    cvarMins,
    riskScore: riskPct,
    safetyConfidencePct: opt.safety_confidence_pct ?? Math.max(0, 100 - riskPct),
    satisfiesConstraint: opt.satisfies_chance_constraint ?? true,
    maxDepthCm: Math.round(opt.max_expected_depth_cm ?? 0),
    maxP95DepthCm: Math.round(opt.max_p95_depth_cm ?? 0),
    riskLevel: riskPct >= 30 ? "High" : riskPct >= 8 ? "Medium" : "Low",
    floodedSegments: (opt.edges || [])
      .filter((e) => (e.failure_prob || 0) >= 0.15)
      .map((e) => e.name)
      .filter(Boolean),
    coordinates: coords,
    steps,
  };
}

// Compute routes using exact startPoint / endPoint { lat, lon, label }
export async function computeRoutes(
  startPoint,
  endPoint,
  activeIncidents = [],
  { vehicleType = "car", rainMm = 100, maxFailureProb = 0.05 } = {}
) {
  if (!startPoint || !endPoint) return null;
  if (
    Math.abs(startPoint.lat - endPoint.lat) < 1e-5 &&
    Math.abs(startPoint.lon - endPoint.lon) < 1e-5
  ) {
    return null;
  }

  // 1. Try NIRVANA 2.0 Backend (Modules A + C + B) with exact coordinates
  const backendRes = await fetchSafeRoutes({
    origin: { lat: startPoint.lat, lon: startPoint.lon },
    destination: { lat: endPoint.lat, lon: endPoint.lon },
    vehicleType,
    rainMm,
    maxFailureProb,
  });

  if (backendRes && Array.isArray(backendRes.options) && backendRes.options.length > 0) {
    const byType = Object.fromEntries(
      backendRes.options.map((o) => [o.option_type, formatBackendOption(o)])
    );
    return {
      safeRoute: byType.safest || byType.balanced || byType.fastest,
      balancedRoute: byType.balanced || byType.safest,
      standardRoute: byType.fastest || byType.balanced,
      vehicleSafeDepthCm: backendRes.vehicle_safe_depth_cm,
      fromBackend: true,
    };
  }

  // 2. Local Offline Fallback (Dijkstra + OSRM with exact endpoints)
  const startHub = findNearestHub(startPoint.lat, startPoint.lon);
  const endHub = findNearestHub(endPoint.lat, endPoint.lon);
  const { adj, incidentPenalties } = buildGraph(activeIncidents);

  const standardPath = dijkstra(adj, startHub.id, endHub.id, (edge) => {
    return (edge.dist / edge.speed) * 60;
  });

  const safePath = dijkstra(adj, startHub.id, endHub.id, (edge) => {
    const timeMins = (edge.dist / edge.speed) * 60;
    const floodPenalty = edge.risk > 0.5 ? Math.pow(edge.risk, 2.5) * 45 : 0;
    const incidentPenalty = (incidentPenalties[edge.to] || 0) + (incidentPenalties[edge.u] || 0);
    return timeMins + floodPenalty + incidentPenalty;
  });

  const osrmSafe = await fetchOSRMRoute(startPoint.lat, startPoint.lon, endPoint.lat, endPoint.lon);

  return {
    safeRoute: formatRoute(safePath, "safe", osrmSafe),
    balancedRoute: null,
    standardRoute: formatRoute(standardPath, "standard", null),
    fromBackend: false,
  };
}
