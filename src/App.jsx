import React, { useEffect, useMemo, useState } from "react";
import {
  addTruckArrival,
  allocateManual,
  autoAssignNext,
  evaluateYardState,
  fetchInitialState,
  releaseDock,
  resetYardState,
  restoreDock,
  setDockMaintenance,
  simulateBreakdown,
  smartAllocateAll,
  uploadCsvArrivals,
} from "./api.js";
import DockGrid from "./components/DockGrid.jsx";
import FcfsComparison from "./components/FcfsComparison.jsx";
import Sidebar from "./components/Sidebar.jsx";

const STORAGE_KEY = "yardiq_state_v1";

const DEFAULT_OPTIONS = {
  trailer_types: ["Dry Van", "Reefer", "Flatbed"],
  cargo_types: ["General Freight", "Cold Chain", "Heavy / Steel", "Hazmat"],
  operations: ["Inbound", "Outbound"],
  priorities: ["Urgent", "Standard", "Low"],
  truck_statuses: ["Waiting", "Docked", "Completed"],
};

function checkPairCompatibility(truck, dock) {
  if (!truck || !dock) return { ok: false, reason: "Select a waiting truck and an available dock." };
  if (!dock.supported_types.includes(truck.trailer_type)) {
    return {
      ok: false,
      reason: `Incompatible trailer: ${truck.truck_id} (${truck.trailer_type}) cannot use ${dock.dock_id} (supports: ${dock.supported_types.join(", ")}).`,
    };
  }
  if (!dock.supported_cargo.includes(truck.cargo_type)) {
    return {
      ok: false,
      reason: `Incompatible cargo: ${truck.truck_id} (${truck.cargo_type}) cannot use ${dock.dock_id} (cargo: ${dock.supported_cargo.join(", ")}).`,
    };
  }
  return { ok: true, reason: `Match (${truck.trailer_type} + ${truck.cargo_type})` };
}

export default function App() {
  const [yard, setYard] = useState(null);
  const [dataSource, setDataSource] = useState("SIMULATED");
  const [sourceDetail, setSourceDetail] = useState("Built-in Sample");
  const [feedback, setFeedback] = useState(null);
  const [eventHistory, setEventHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const [selectedTruckId, setSelectedTruckId] = useState("");
  const [selectedDockId, setSelectedDockId] = useState("");
  const [breakdownDockId, setBreakdownDockId] = useState("");

  const [filters, setFilters] = useState({
    search: "",
    statuses: DEFAULT_OPTIONS.truck_statuses,
    priorities: DEFAULT_OPTIONS.priorities,
    trailers: DEFAULT_OPTIONS.trailer_types,
    cargos: DEFAULT_OPTIONS.cargo_types,
  });

  function persistClientSnapshot(nextYard, nextSource, nextDetail) {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          trucks: nextYard.trucks,
          docks: nextYard.docks,
          dataSource: nextSource,
          sourceDetail: nextDetail,
        })
      );
    } catch {
      // Ignore storage quota errors cleanly
    }
  }

  function applyApiResponse(res, overrideSource, overrideDetail) {
    const nextSource = res.data_source || overrideSource || dataSource;
    const nextDetail = res.source_detail || overrideDetail || sourceDetail;

    setYard(res);
    setDataSource(nextSource);
    setSourceDetail(nextDetail);
    persistClientSnapshot(res, nextSource, nextDetail);

    if (res.message) {
      setFeedback({ ok: res.ok !== false, message: res.message });
    }
    if (Array.isArray(res.events) && res.events.length > 0) {
      setEventHistory((prev) => [...res.events, ...prev].slice(0, 15));
    }
  }

  useEffect(() => {
    let active = true;
    async function boot() {
      setLoading(true);
      try {
        let saved = null;
        try {
          const raw = localStorage.getItem(STORAGE_KEY);
          if (raw) saved = JSON.parse(raw);
        } catch {
          saved = null;
        }

        if (saved && Array.isArray(saved.trucks) && Array.isArray(saved.docks) && saved.docks.length > 0) {
          const res = await evaluateYardState(saved.trucks, saved.docks);
          if (!active) return;
          applyApiResponse(
            res,
            saved.dataSource || "SIMULATED",
            saved.sourceDetail || "Restored Session"
          );
        } else {
          const res = await fetchInitialState();
          if (!active) return;
          applyApiResponse(res, "SIMULATED", "Built-in Sample");
        }
      } catch (err) {
        if (!active) return;
        setFeedback({ ok: false, message: `Failed to initialize yard API: ${err.message}` });
      } finally {
        if (active) setLoading(false);
      }
    }
    boot();
    return () => {
      active = false;
    };
  }, []);

  const trucks = yard?.trucks || [];
  const docks = yard?.docks || [];
  const options = yard?.options || DEFAULT_OPTIONS;
  const kpis = yard?.kpis;
  const waitEstimates = yard?.wait_estimates || {};
  const recommendations = yard?.recommendations || {};

  const waitingTrucks = useMemo(() => trucks.filter((t) => t.status === "Waiting"), [trucks]);
  const availableDocks = useMemo(() => docks.filter((d) => d.status === "Available"), [docks]);
  const nonBreakdownDocks = useMemo(() => docks.filter((d) => d.status !== "Breakdown"), [docks]);

  useEffect(() => {
    if (waitingTrucks.length > 0 && !waitingTrucks.some((t) => t.truck_id === selectedTruckId)) {
      setSelectedTruckId(waitingTrucks[0].truck_id);
    } else if (waitingTrucks.length === 0) {
      setSelectedTruckId("");
    }
  }, [waitingTrucks, selectedTruckId]);

  useEffect(() => {
    if (availableDocks.length > 0 && !availableDocks.some((d) => d.dock_id === selectedDockId)) {
      setSelectedDockId(availableDocks[0].dock_id);
    } else if (availableDocks.length === 0) {
      setSelectedDockId("");
    }
  }, [availableDocks, selectedDockId]);

  useEffect(() => {
    if (nonBreakdownDocks.length > 0 && !nonBreakdownDocks.some((d) => d.dock_id === breakdownDockId)) {
      setBreakdownDockId(nonBreakdownDocks[0].dock_id);
    } else if (nonBreakdownDocks.length === 0) {
      setBreakdownDockId("");
    }
  }, [nonBreakdownDocks, breakdownDockId]);

  const trucksById = useMemo(() => {
    const map = {};
    for (const trk of trucks) map[trk.truck_id] = trk;
    return map;
  }, [trucks]);

  const filteredTrucks = useMemo(() => {
    const query = filters.search.trim().toLowerCase();
    return trucks.filter((t) => {
      if (!filters.statuses.includes(t.status)) return false;
      if (!filters.priorities.includes(t.priority)) return false;
      if (!filters.trailers.includes(t.trailer_type)) return false;
      if (!filters.cargos.includes(t.cargo_type)) return false;
      if (query && !t.truck_id.toLowerCase().includes(query) && !t.carrier.toLowerCase().includes(query)) {
        return false;
      }
      return true;
    });
  }, [trucks, filters]);

  async function runAction(actionFn, overrideSource, overrideDetail) {
    setBusy(true);
    try {
      const res = await actionFn();
      applyApiResponse(res, overrideSource, overrideDetail);
      return res.ok !== false;
    } catch (err) {
      setFeedback({ ok: false, message: err.message || "API request failed." });
      return false;
    } finally {
      setBusy(false);
    }
  }

  const selectedTruck = waitingTrucks.find((t) => t.truck_id === selectedTruckId) || null;
  const selectedDock = availableDocks.find((d) => d.dock_id === selectedDockId) || null;
  const pairCheck = checkPairCompatibility(selectedTruck, selectedDock);
  const activeRec = selectedTruck ? recommendations[selectedTruck.truck_id] : null;

  if (loading && !yard) {
    return (
      <div className="main-content">
        <div className="banner banner-info">Loading YARDIQ Dock Supervisor Console...</div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <Sidebar
        options={options}
        filters={filters}
        onFilterChange={setFilters}
        busy={busy}
        onCsvUpload={(csvText, filename) => runAction(() => uploadCsvArrivals(csvText, filename))}
        onReset={async () => {
          setEventHistory([]);
          await runAction(() => resetYardState(), "SIMULATED", "Built-in Sample");
        }}
        onAddTruck={(form) => {
          const nextDetail = dataSource === "SIMULATED" ? "Built-in Sample + Manual" : `${sourceDetail} + Manual`;
          return runAction(() => addTruckArrival(trucks, docks, form), dataSource, nextDetail);
        }}
      />

      <main className="main-content">
        <header className="top-header">
          <div>
            <h1>YARDIQ Dock Supervisor Console</h1>
            <p>Rule-Based Dispatch, Cargo Compatibility, Wait Estimation &amp; Breakdown Recovery</p>
          </div>
          <div className="status-strip">
            <span className={`pill ${dataSource === "USER CSV" ? "pill-csv" : "pill-sim"}`}>
              DATA SOURCE: {dataSource} ({sourceDetail})
            </span>
            <span className="pill pill-computed">ANALYTICS: COMPUTED</span>
            <span className="pill pill-muted">
              {kpis?.breakdown_docks > 0
                ? `SIMULATION: ${kpis.breakdown_docks} Breakdown(s) Active`
                : "SIMULATION: Local Rule-Based Engine (No External APIs)"}
            </span>
          </div>
        </header>

        {feedback && (
          <div className={`banner ${feedback.ok ? "banner-ok" : "banner-err"}`}>
            <strong>{feedback.ok ? "Status:" : "Action Rejected:"}</strong> {feedback.message}
          </div>
        )}

        {kpis && (
          <section className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-label">Available Docks</div>
              <div className="kpi-value">
                {kpis.available_docks} / {kpis.total_docks}
              </div>
              <div className="kpi-sub">
                {kpis.offline_docks} offline ({kpis.breakdown_docks} breakdown)
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Waiting Queue</div>
              <div className="kpi-value">{kpis.waiting_trucks}</div>
              <div className="kpi-sub">{kpis.urgent_waiting} urgent</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Active Docked</div>
              <div className="kpi-value">{kpis.docked_trucks}</div>
              <div className="kpi-sub">{kpis.completed_trucks} completed</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Avg Est. Wait</div>
              <div className="kpi-value">{kpis.avg_wait_mins} min</div>
              <div className="kpi-sub">Urgent avg: {kpis.urgent_avg_wait_mins} min</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Operational Utilization</div>
              <div className="kpi-value">{kpis.utilization_pct}%</div>
              <div className="kpi-sub">{kpis.occupied_docks} occupied</div>
            </div>
          </section>
        )}

        <section className="panel-split">
          <div className="panel">
            <h2 className="panel-title">Smart Truck-to-Dock Allocation</h2>
            {waitingTrucks.length === 0 ? (
              <div className="banner banner-info">No waiting trucks in queue.</div>
            ) : availableDocks.length === 0 ? (
              <div className="banner banner-warn">
                No docks are currently available. Release an occupied dock or restore an offline dock.
              </div>
            ) : (
              <>
                <div className="alloc-selectors">
                  <div className="field-group">
                    <label htmlFor="alloc-truck">Waiting Truck</label>
                    <select
                      id="alloc-truck"
                      className="select"
                      value={selectedTruckId}
                      onChange={(e) => setSelectedTruckId(e.target.value)}
                    >
                      {waitingTrucks.map((t) => (
                        <option key={t.truck_id} value={t.truck_id}>
                          {t.truck_id} | {t.carrier} ({t.trailer_type} · {t.cargo_type} · {t.priority} · ETA {t.eta})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field-group">
                    <label htmlFor="alloc-dock">Available Dock</label>
                    <select
                      id="alloc-dock"
                      className="select"
                      value={selectedDockId}
                      onChange={(e) => setSelectedDockId(e.target.value)}
                    >
                      {availableDocks.map((d) => (
                        <option key={d.dock_id} value={d.dock_id}>
                          {d.dock_id} | {d.zone} (Trailers: {d.supported_types.join(", ")} | Cargo:{" "}
                          {d.supported_cargo.join(", ")})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="muted">
                  <strong>Selected Pair Check:</strong> {pairCheck.reason}
                </div>

                {activeRec && (
                  <div className={`banner ${activeRec.recommended_dock ? "banner-info" : "banner-warn"}`}>
                    {activeRec.recommended_dock ? (
                      <>
                        <strong>
                          Recommended Dock for {selectedTruck.truck_id}: {activeRec.recommended_dock} (
                          {activeRec.recommended_zone})
                        </strong>{" "}
                        — {activeRec.reason}
                      </>
                    ) : (
                      <>
                        <strong>No Recommended Dock for {selectedTruck?.truck_id}:</strong> {activeRec.reason}
                      </>
                    )}
                  </div>
                )}

                <div className="alloc-actions">
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={busy}
                    onClick={() => runAction(() => allocateManual(trucks, docks, selectedTruckId, selectedDockId))}
                  >
                    Assign Dock
                  </button>
                  <button
                    type="button"
                    className="btn"
                    disabled={busy}
                    onClick={() => runAction(() => autoAssignNext(trucks, docks))}
                  >
                    Auto-Assign Next
                  </button>
                  <button
                    type="button"
                    className="btn"
                    disabled={busy}
                    onClick={() => runAction(() => smartAllocateAll(trucks, docks))}
                  >
                    Smart Allocate All
                  </button>
                </div>
              </>
            )}
          </div>

          <div className="panel">
            <h2 className="panel-title">Dock Breakdown Simulator</h2>
            {nonBreakdownDocks.length === 0 ? (
              <div className="banner banner-warn">All docks are in Breakdown state. Restore a dock below.</div>
            ) : (
              <>
                <div className="field-group">
                  <label htmlFor="breakdown-dock">Target Dock</label>
                  <select
                    id="breakdown-dock"
                    className="select"
                    value={breakdownDockId}
                    onChange={(e) => setBreakdownDockId(e.target.value)}
                  >
                    {nonBreakdownDocks.map((d) => (
                      <option key={d.dock_id} value={d.dock_id}>
                        {d.dock_id} · {d.zone} ({d.status})
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  type="button"
                  className="btn btn-danger btn-full"
                  disabled={busy || !breakdownDockId}
                  onClick={() => runAction(() => simulateBreakdown(trucks, docks, breakdownDockId))}
                >
                  Simulate Breakdown &amp; Reschedule
                </button>
                <span className="muted">
                  Marks the target dock offline, returns any assigned truck to Waiting, and auto-reschedules compatible docks.
                </span>
              </>
            )}
          </div>
        </section>

        {eventHistory.length > 0 && (
          <section className="panel">
            <h2 className="panel-title">Dispatch &amp; Breakdown Action History</h2>
            <ul className="event-list">
              {eventHistory.map((item, idx) => (
                <li key={`${idx}-${item}`}>{item}</li>
              ))}
            </ul>
          </section>
        )}

        <DockGrid
          docks={docks}
          trucksById={trucksById}
          busy={busy}
          onRelease={(dockId, markCompleted) =>
            runAction(() => releaseDock(trucks, docks, dockId, markCompleted))
          }
          onMaintenance={(dockId, maint) =>
            runAction(() => setDockMaintenance(trucks, docks, dockId, maint))
          }
          onRestore={(dockId) => runAction(() => restoreDock(trucks, docks, dockId))}
        />

        <FcfsComparison comparison={yard?.comparison} />

        <section className="panel">
          <h2 className="panel-title">Truck Arrival Schedule &amp; Wait-Time Estimates</h2>
          {filteredTrucks.length === 0 ? (
            <div className="banner banner-info">No trucks match the current sidebar filters.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Truck ID</th>
                    <th>Carrier</th>
                    <th>Trailer</th>
                    <th>Cargo</th>
                    <th>Operation</th>
                    <th>Priority</th>
                    <th>ETA</th>
                    <th>Status</th>
                    <th>Assigned Dock</th>
                    <th>Est. Wait</th>
                    <th>Projected Dock</th>
                    <th>Selection / Projection Reason</th>
                    <th>Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredTrucks.map((truck) => {
                    const est = waitEstimates[truck.truck_id];
                    let waitStr = "-";
                    let projDock = "-";
                    let reasonStr = "Completed";
                    if (truck.status === "Waiting") {
                      waitStr = est && est.est_wait_mins !== null ? `${est.est_wait_mins} min` : "Blocked";
                      projDock = est ? est.projected_dock : "-";
                      reasonStr = est?.reason || "-";
                    } else if (truck.status === "Docked") {
                      waitStr = "0 min (Active)";
                      projDock = truck.assigned_dock || "-";
                      reasonStr = truck.allocation_reason || "Assigned to dock";
                    }

                    return (
                      <tr key={truck.truck_id}>
                        <td className="mono">{truck.truck_id}</td>
                        <td>{truck.carrier}</td>
                        <td>{truck.trailer_type}</td>
                        <td>{truck.cargo_type}</td>
                        <td>{truck.operation}</td>
                        <td>
                          <span className={`badge badge-${truck.priority}`}>{truck.priority}</span>
                        </td>
                        <td className="mono">{truck.eta}</td>
                        <td>
                          <span className={`badge badge-${truck.status}`}>{truck.status}</span>
                        </td>
                        <td className="mono">{truck.assigned_dock || "-"}</td>
                        <td className="mono">{waitStr}</td>
                        <td className="mono">{projDock}</td>
                        <td>{reasonStr}</td>
                        <td>{truck.notes || "-"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          <div className="muted">
            Showing {filteredTrucks.length} of {trucks.length} trucks
          </div>
        </section>
      </main>
    </div>
  );
}
