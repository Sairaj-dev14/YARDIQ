/**
 * Client wrapper for the YARDIQ Python serverless API (/api/*).
 * Sends stateless yard state (trucks, docks) on each mutation so serverless
 * invocations remain 100% stateless and Vercel-compatible.
 */

async function requestJson(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });

  const text = await response.text();
  let data;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    throw new Error(`Unexpected response from ${url} (${response.status})`);
  }

  if (!response.ok) {
    const detail = data?.detail || data?.message || `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return data;
}

export function fetchInitialState() {
  return requestJson("/api/initial");
}

export function evaluateYardState(trucks, docks) {
  return requestJson("/api/state/evaluate", {
    method: "POST",
    body: JSON.stringify({ trucks, docks }),
  });
}

export function resetYardState() {
  return requestJson("/api/reset", { method: "POST" });
}

export function allocateManual(trucks, docks, truckId, dockId) {
  return requestJson("/api/allocate", {
    method: "POST",
    body: JSON.stringify({ trucks, docks, truck_id: truckId, dock_id: dockId }),
  });
}

export function autoAssignNext(trucks, docks) {
  return requestJson("/api/auto-assign", {
    method: "POST",
    body: JSON.stringify({ trucks, docks }),
  });
}

export function smartAllocateAll(trucks, docks) {
  return requestJson("/api/smart-allocate", {
    method: "POST",
    body: JSON.stringify({ trucks, docks }),
  });
}

export function releaseDock(trucks, docks, dockId, markCompleted = true) {
  return requestJson("/api/release", {
    method: "POST",
    body: JSON.stringify({ trucks, docks, dock_id: dockId, mark_completed: markCompleted }),
  });
}

export function setDockMaintenance(trucks, docks, dockId, maintenance) {
  return requestJson("/api/maintenance", {
    method: "POST",
    body: JSON.stringify({ trucks, docks, dock_id: dockId, maintenance }),
  });
}

export function simulateBreakdown(trucks, docks, dockId) {
  return requestJson("/api/breakdown", {
    method: "POST",
    body: JSON.stringify({ trucks, docks, dock_id: dockId }),
  });
}

export function restoreDock(trucks, docks, dockId) {
  return requestJson("/api/restore", {
    method: "POST",
    body: JSON.stringify({ trucks, docks, dock_id: dockId }),
  });
}

export function addTruckArrival(trucks, docks, truckInput) {
  return requestJson("/api/trucks", {
    method: "POST",
    body: JSON.stringify({ trucks, docks, ...truckInput }),
  });
}

export function uploadCsvArrivals(csvText, filename, trucks = null, docks = null) {
  const payload = { csv_text: csvText, filename };
  if (Array.isArray(trucks) && Array.isArray(docks)) {
    payload.trucks = trucks;
    payload.docks = docks;
  }
  return requestJson("/api/csv", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function checkCompatibility(trucks, docks, truckId, dockId) {
  return requestJson("/api/check-compatibility", {
    method: "POST",
    body: JSON.stringify({ trucks, docks, truck_id: truckId, dock_id: dockId }),
  });
}
