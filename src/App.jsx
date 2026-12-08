import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  addTruckArrival,
  allocateManual,
  autoAssignNext,
  checkCompatibility,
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
import ActivityView from "./components/ActivityView.jsx";
import AllocationView from "./components/AllocationView.jsx";
import AnalyticsView from "./components/AnalyticsView.jsx";
import DockGrid from "./components/DockGrid.jsx";
import Overview from "./components/Overview.jsx";
import QueueView from "./components/QueueView.jsx";
import Sidebar, { VIEWS } from "./components/Sidebar.jsx";
import { Icon, sortWaiting } from "./components/ui.jsx";

const STORAGE_KEY = "yardiq_state_v1";
const ACTIVITY_KEY = "yardiq_activity_v1";
const ACTIVITY_LIMIT = 300;

const DEFAULT_OPTIONS = {
  trailer_types: ["Dry Van", "Reefer", "Flatbed"],
  cargo_types: ["General Freight", "Cold Chain", "Heavy / Steel", "Hazmat"],
  operations: ["Inbound", "Outbound"],
  priorities: ["Urgent", "Standard", "Low"],
  truck_statuses: ["Waiting", "Docked", "Completed"],
};

const VIEW_META = {
  overview: ["Overview", "Operational summary and next actions"],
  docks: ["Dock management", "Dock layout, status, maintenance and breakdown recovery"],
  queue: ["Truck queue", "Incoming trucks, intake and CSV upload"],
  allocation: ["Smart allocation", "Recommendations, explanations and manual override"],
  analytics: ["Analytics", "Estimated waiting time, turnaround and FCFS comparison"],
  activity: ["Activity history", "Arrivals, assignments, releases, maintenance and recovery"],
};

function readView() {
  const id = window.location.hash.replace("#", "");
  return VIEWS.some((v) => v.id === id) ? id : "overview";
}

function loadActivity() {
  try {
    const raw = localStorage.getItem(ACTIVITY_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

let activitySeq = 0;
function makeEntry(kind, text) {
  activitySeq += 1;
  return { id: `${Date.now()}-${activitySeq}`, time: new Date().toISOString(), kind, text };
}

function classifyEvent(actionKind, text, index, ok) {
  if (!ok) return "alert";
  if (actionKind === "breakdown") {
    if (index === 0) return "breakdown";
    if (text.startsWith("Auto-rescheduled") || text.includes("No compatible")) return "recovery";
    return "assignment";
  }
  return actionKind;
}

export default function App() {
  const [view, setView] = useState(readView);
  const [yard, setYard] = useState(null);
  const [dataSource, setDataSource] = useState("SIMULATED");
  const [sourceDetail, setSourceDetail] = useState("Built-in Sample");
  const [feedback, setFeedback] = useState(null);
  const [activity, setActivity] = useState(loadActivity);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const [selectedTruckId, setSelectedTruckId] = useState("");
  const [selectedDockId, setSelectedDockId] = useState("");
  const [pairCheck, setPairCheck] = useState(null);

  useEffect(() => {
    const onHash = () => setView(readView());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const navigate = useCallback((id) => {
    window.location.hash = id;
    setView(id);
    setFeedback(null);
    window.scrollTo({ top: 0 });
  }, []);

  useEffect(() => {
    try {
      localStorage.setItem(ACTIVITY_KEY, JSON.stringify(activity));
    } catch {
      // storage unavailable; the log stays in memory only
    }
  }, [activity]);

  function persistClientSnapshot(nextYard, nextSource, nextDetail) {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ trucks: nextYard.trucks, docks: nextYard.docks, dataSource: nextSource, sourceDetail: nextDetail })
      );
    } catch {
      // ignore storage quota errors
    }
  }

  function applyApiResponse(res, kind, overrideSource, overrideDetail) {
    const ok = res?.ok === true;
    if (ok || !kind) {
      const nextSource = res.data_source || overrideSource || dataSource;
      const nextDetail = res.source_detail || overrideDetail || sourceDetail;
      setYard(res);
      setDataSource(nextSource);
      setSourceDetail(nextDetail);
      persistClientSnapshot(res, nextSource, nextDetail);
    }

    if (kind && res?.message) setFeedback({ ok, message: res.message });

    if (kind) {
      const texts = Array.isArray(res?.events) && res.events.length > 0 ? res.events : !ok && res?.message ? [res.message] : [];
      if (texts.length > 0) {
        const entries = texts.map((t, i) => makeEntry(classifyEvent(kind, t, i, ok), t)).reverse();
        setActivity((prev) => [...entries, ...prev].slice(0, ACTIVITY_LIMIT));
      }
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
          try {
            const res = await evaluateYardState(saved.trucks, saved.docks);
            if (!active) return;
            applyApiResponse(res, null, saved.dataSource || "SIMULATED", saved.sourceDetail || "Restored Session");
            return;
          } catch {
            // Stored session was invalid or stale; fall back cleanly to built-in sample data.
          }
        }
        const res = await fetchInitialState();
        if (!active) return;
        applyApiResponse(res, null, "SIMULATED", "Built-in Sample");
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const trucks = yard?.trucks || [];
  const docks = yard?.docks || [];
  const options = yard?.options || DEFAULT_OPTIONS;
  const kpis = yard?.kpis;
  const waitEstimates = yard?.wait_estimates || {};
  const recommendations = yard?.recommendations || {};

  const waitingTrucks = useMemo(() => trucks.filter((t) => t.status === "Waiting"), [trucks]);
  const availableDocks = useMemo(() => docks.filter((d) => d.status === "Available"), [docks]);
  const trucksById = useMemo(() => Object.fromEntries(trucks.map((t) => [t.truck_id, t])), [trucks]);

  useEffect(() => {
    if (waitingTrucks.length === 0) {
      if (selectedTruckId) setSelectedTruckId("");
    } else if (!waitingTrucks.some((t) => t.truck_id === selectedTruckId)) {
      setSelectedTruckId(sortWaiting(waitingTrucks)[0].truck_id);
    }
  }, [waitingTrucks, selectedTruckId]);

  // Preselect the engine's recommended dock whenever the truck or recommendations change.
  useEffect(() => {
    const rec = recommendations[selectedTruckId]?.recommended_dock;
    if (rec && availableDocks.some((d) => d.dock_id === rec)) {
      setSelectedDockId(rec);
    } else if (!availableDocks.some((d) => d.dock_id === selectedDockId)) {
      setSelectedDockId(availableDocks[0]?.dock_id || "");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedTruckId, recommendations, availableDocks]);

  // Authoritative compatibility check from the backend for the selected pair when viewing allocation.
  useEffect(() => {
    const validSelection =
      view === "allocation" &&
      Boolean(yard) &&
      waitingTrucks.some((t) => t.truck_id === selectedTruckId) &&
      availableDocks.some((d) => d.dock_id === selectedDockId);
    if (!validSelection) {
      setPairCheck(null);
      return undefined;
    }
    let live = true;
    checkCompatibility(trucks, docks, selectedTruckId, selectedDockId)
      .then((r) => live && setPairCheck({ compatible: Boolean(r.compatible), reason: r.reason }))
      .catch(() => live && setPairCheck(null));
    return () => {
      live = false;
    };
  }, [view, selectedTruckId, selectedDockId, yard, trucks, docks, waitingTrucks, availableDocks]);

  async function runAction(actionFn, kind, overrideSource, overrideDetail) {
    if (busyRef.current) return false;
    busyRef.current = true;
    setBusy(true);
    try {
      const res = await actionFn();
      applyApiResponse(res, kind, overrideSource, overrideDetail);
      return res?.ok === true;
    } catch (err) {
      const message = err.message || "API request failed.";
      setFeedback({ ok: false, message });
      setActivity((prev) => [makeEntry("alert", message), ...prev].slice(0, ACTIVITY_LIMIT));
      return false;
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  const assign = (truckId, dockId) => runAction(() => allocateManual(trucks, docks, truckId, dockId), "assignment");
  const autoAssign = () => runAction(() => autoAssignNext(trucks, docks), "assignment");
  const smartAll = () => runAction(() => smartAllocateAll(trucks, docks), "assignment");

  function openAllocation(truckId) {
    if (truckId) setSelectedTruckId(truckId);
    navigate("allocation");
  }

  if (loading && !yard) {
    return (
      <div className="boot">
        <div className="boot-card">
          <div className="rail-logo" aria-hidden="true">YQ</div>
          <div>
            <strong>Loading YARDIQ</strong>
            <p>Connecting to the allocation engine…</p>
          </div>
        </div>
      </div>
    );
  }

  if (!yard) {
    return (
      <div className="boot">
        <div className="boot-card error">
          <div>
            <strong>Unable to reach the YARDIQ API</strong>
            <p>{feedback?.message || "The yard state could not be loaded."}</p>
            <button type="button" className="btn btn-primary" onClick={() => window.location.reload()}>Retry</button>
          </div>
        </div>
      </div>
    );
  }

  const counts = {
    queue: kpis.waiting_trucks ? { value: kpis.waiting_trucks } : null,
    docks: kpis.breakdown_docks ? { value: kpis.breakdown_docks, tone: "danger" } : null,
  };
  const [title, subtitle] = VIEW_META[view];
  const selectedTruck = waitingTrucks.find((t) => t.truck_id === selectedTruckId) || null;

  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">Skip to main content</a>
      <Sidebar view={view} onNavigate={navigate} counts={counts} dataSource={dataSource} sourceDetail={sourceDetail} />

      <div className="main">
        <header className="topbar">
          <div>
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>
          <div className="status-strip">
            <span className={`pill ${dataSource === "USER CSV" ? "pill-csv" : "pill-sim"}`}>Data: {dataSource}</span>
            <span className="pill pill-muted">Analytics: computed estimates</span>
            {kpis.breakdown_docks > 0 && <span className="pill pill-alert">{kpis.breakdown_docks} breakdown active</span>}
            {busy && <span className="pill pill-busy">Working…</span>}
          </div>
        </header>

        {feedback && (
          <div
            className={`banner ${feedback.ok ? "banner-ok" : "banner-err"}`}
            role={feedback.ok ? "status" : "alert"}
            aria-live={feedback.ok ? "polite" : "assertive"}
          >
            <Icon name={feedback.ok ? "check" : "warn"} size={16} />
            <span><strong>{feedback.ok ? "Done." : "Not applied."}</strong> {feedback.message}</span>
            <button type="button" className="banner-close" aria-label="Dismiss message" onClick={() => setFeedback(null)}>
              <Icon name="close" size={14} />
            </button>
          </div>
        )}

        <main id="main-content" tabIndex={-1} className="content">
          {view === "overview" && (
            <Overview
              kpis={kpis}
              trucks={trucks}
              docks={docks}
              waitingTrucks={waitingTrucks}
              waitEstimates={waitEstimates}
              recommendations={recommendations}
              activity={activity}
              busy={busy}
              onAssignRecommended={assign}
              onAutoAssign={autoAssign}
              onSmartAll={smartAll}
              onNavigate={navigate}
              onOpenAllocation={openAllocation}
            />
          )}

          {view === "docks" && (
            <DockGrid
              docks={docks}
              trucksById={trucksById}
              busy={busy}
              hasWaiting={waitingTrucks.length > 0}
              onRelease={(dockId, done) => runAction(() => releaseDock(trucks, docks, dockId, done), "release")}
              onMaintenance={(dockId, maint) => runAction(() => setDockMaintenance(trucks, docks, dockId, maint), "maintenance")}
              onRestore={(dockId) => {
                const wasBreakdown = docks.find((d) => d.dock_id === dockId)?.status === "Breakdown";
                return runAction(() => restoreDock(trucks, docks, dockId), wasBreakdown ? "recovery" : "maintenance");
              }}
              onBreakdown={(dockId) => runAction(() => simulateBreakdown(trucks, docks, dockId), "breakdown")}
              onAssignHere={(dockId) => {
                setSelectedDockId(dockId);
                navigate("allocation");
              }}
            />
          )}

          {view === "queue" && (
            <QueueView
              trucks={trucks}
              options={options}
              waitEstimates={waitEstimates}
              busy={busy}
              dataSource={dataSource}
              sourceDetail={sourceDetail}
              onAddTruck={(form) => {
                const nextDetail = dataSource === "SIMULATED" ? "Built-in Sample + Manual" : `${sourceDetail} + Manual`;
                return runAction(() => addTruckArrival(trucks, docks, form), "arrival", dataSource, nextDetail);
              }}
              onCsvUpload={(csvText, filename) =>
                runAction(() => {
                  if (new Blob([csvText]).size > 512 * 1024) {
                    return Promise.reject(new Error("CSV file exceeds the 512 KB upload limit."));
                  }
                  return uploadCsvArrivals(csvText, filename, trucks, docks);
                }, "arrival")
              }
              onReset={() => {
                setPairCheck(null);
                return runAction(() => resetYardState(), "system", "SIMULATED", "Built-in Sample");
              }}
              onAssign={openAllocation}
            />
          )}

          {view === "allocation" && (
            <AllocationView
              waitingTrucks={waitingTrucks}
              docks={docks}
              selectedTruck={selectedTruck}
              selectedDockId={selectedDockId}
              recommendation={selectedTruck ? recommendations[selectedTruck.truck_id] : null}
              pairCheck={pairCheck}
              waitEstimates={waitEstimates}
              busy={busy}
              onSelectTruck={setSelectedTruckId}
              onSelectDock={setSelectedDockId}
              onAssign={assign}
              onAutoAssign={autoAssign}
              onSmartAll={smartAll}
            />
          )}

          {view === "analytics" && (
            <AnalyticsView
              kpis={kpis}
              comparison={yard.comparison}
              docks={docks}
              waitingTrucks={waitingTrucks}
              waitEstimates={waitEstimates}
            />
          )}

          {view === "activity" && <ActivityView activity={activity} onClear={() => setActivity([])} />}
        </main>
      </div>
    </div>
  );
}
