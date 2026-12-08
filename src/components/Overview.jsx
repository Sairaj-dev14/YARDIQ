import React from "react";
import { Badge, Empty, PanelHead, formatTime, sortWaiting, waitLabel } from "./ui.jsx";

export function KpiStrip({ items }) {
  return (
    <section className="kpi-strip" aria-label="Key figures">
      {items.map((k) => (
        <div className="kpi" key={k.label}>
          <div className="kpi-label">{k.label}</div>
          <div className="kpi-value">{k.value}</div>
          <div className="kpi-sub">{k.sub}</div>
        </div>
      ))}
    </section>
  );
}

function nextAction({ kpis, waitingTrucks, docks, recommendations }) {
  const broken = docks.filter((d) => d.status === "Breakdown");
  const assignable = waitingTrucks.filter((t) => recommendations[t.truck_id]?.recommended_dock);
  if (waitingTrucks.length === 0 && broken.length === 0) {
    return { tone: "ok", text: "Queue is clear. No trucks are waiting.", actions: [] };
  }
  if (assignable.length > 0) {
    return {
      tone: kpis.urgent_waiting > 0 ? "warn" : "info",
      text: `${assignable.length} of ${waitingTrucks.length} waiting truck(s) have a compatible available dock${
        kpis.urgent_waiting > 0 ? `, ${kpis.urgent_waiting} urgent` : ""
      }.`,
      actions: ["auto", "all"],
    };
  }
  if (waitingTrucks.length > 0) {
    return {
      tone: "warn",
      text: `${waitingTrucks.length} truck(s) waiting but no available dock is compatible. Release or restore a dock.`,
      actions: ["docks"],
    };
  }
  return { tone: "warn", text: `${broken.length} dock(s) in breakdown. Restore when repaired.`, actions: ["docks"] };
}

export default function Overview({
  kpis, trucks, docks, waitingTrucks, waitEstimates, recommendations, activity,
  busy, onAssignRecommended, onAutoAssign, onSmartAll, onNavigate, onOpenAllocation,
}) {
  const na = nextAction({ kpis, waitingTrucks, docks, recommendations });
  const queue = sortWaiting(waitingTrucks).slice(0, 8);
  const operational = kpis.total_docks - kpis.offline_docks;
  const statusCount = (s) => docks.filter((d) => d.status === s).length;


  return (
    <>
      <KpiStrip
        items={[
          { label: "Total trucks", value: trucks.length, sub: `${kpis.completed_trucks} completed` },
          { label: "Waiting", value: kpis.waiting_trucks, sub: `${kpis.urgent_waiting} urgent` },
          { label: "Active docks", value: kpis.occupied_docks, sub: `of ${operational} operational` },
          { label: "Available docks", value: kpis.available_docks, sub: `${kpis.offline_docks} offline` },
          { label: "Utilization", value: `${kpis.utilization_pct}%`, sub: "occupied / operational" },
        ]}
      />

      <section className={`next-action tone-${na.tone}`}>
        <div>
          <div className="next-label">Next action</div>
          <div className="next-text">{na.text}</div>
        </div>
        <div className="next-buttons">
          {na.actions.includes("auto") && (
            <button type="button" className="btn btn-primary" disabled={busy} onClick={onAutoAssign}>Auto-Assign Next</button>
          )}
          {na.actions.includes("all") && (
            <button type="button" className="btn" disabled={busy} onClick={onSmartAll}>Smart Allocate All</button>
          )}
          {na.actions.includes("docks") && (
            <button type="button" className="btn" onClick={() => onNavigate("docks")}>Open Docks</button>
          )}
        </div>
      </section>

      <div className="grid-2">
        <section className="panel">
          <PanelHead
            title="Priority queue"
            meta="Ordered by priority, then ETA. Wait values are estimates."
          >
            <button type="button" className="btn btn-sm" onClick={() => onNavigate("queue")}>Full queue</button>
          </PanelHead>
          {queue.length === 0 ? (
            <Empty>No trucks waiting.</Empty>
          ) : (
            <div className="table-wrap">
              <table className="tbl">
                <thead>
                  <tr>
                    <th scope="col">Truck</th><th scope="col">Priority</th><th scope="col">ETA</th><th scope="col">Load</th><th scope="col">Est. wait</th><th scope="col">Recommended</th><th scope="col"><span className="sr-only">Action</span></th>
                  </tr>
                </thead>
                <tbody>
                  {queue.map((t) => {
                    const rec = recommendations[t.truck_id];
                    return (
                      <tr key={t.truck_id}>
                        <td><div className="mono strong">{t.truck_id}</div><div className="sub">{t.carrier}</div></td>
                        <td><Badge kind={t.priority} /></td>
                        <td className="mono">{t.eta}</td>
                        <td className="nowrap"><div>{t.trailer_type}</div><div className="sub">{t.cargo_type}</div></td>
                        <td className="mono">{waitLabel(waitEstimates[t.truck_id])}</td>
                        <td className="mono">{rec?.recommended_dock || <span className="sub">None free</span>}</td>
                        <td className="right">
                          {rec?.recommended_dock ? (
                            <button
                              type="button"
                              className="btn btn-sm"
                              aria-label={`Assign ${t.truck_id} to ${rec.recommended_dock}`}
                              disabled={busy}
                              onClick={() => onAssignRecommended(t.truck_id, rec.recommended_dock)}
                            >
                              Assign
                            </button>
                          ) : (
                            <button type="button" className="btn btn-sm btn-ghost" onClick={() => onOpenAllocation(t.truck_id)}>
                              Review
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          {waitingTrucks.length > queue.length && (
            <div className="panel-foot">Showing {queue.length} of {waitingTrucks.length} waiting trucks.</div>
          )}
        </section>

        <div className="stack">
          <section className="panel">
            <PanelHead title="Dock utilization" meta={`${kpis.occupied_docks} of ${operational} operational docks occupied`} />
            <div className="meter" role="img" aria-label={`${kpis.utilization_pct} percent utilization`}>
              <span style={{ width: `${kpis.utilization_pct}%` }} />
            </div>
            <div className="legend">
              {["Available", "Occupied", "Maintenance", "Breakdown"].map((s) => (
                <span key={s}><i className={`dot dot-${s.toLowerCase()}`} />{s} {statusCount(s)}</span>
              ))}
            </div>
            <div className="dock-strip">
              {docks.map((d) => (
                <button
                  key={d.dock_id}
                  type="button"
                  className={`dock-chip st-${d.status.toLowerCase()}`}
                  onClick={() => onNavigate("docks")}
                  title={`${d.dock_id} · ${d.zone} · ${d.status}`}
                >
                  <span className="mono strong">{d.dock_id}</span>
                  <span className="dock-chip-sub">
                    {d.status === "Occupied" && d.assigned_truck
                      ? `${d.assigned_truck} · ${d.remaining_mins ?? 0}m`
                      : d.status}
                  </span>
                </button>
              ))}
            </div>
          </section>

          <section className="panel">
            <PanelHead title="Recent activity" meta="This browser session">
              <button type="button" className="btn btn-sm" onClick={() => onNavigate("activity")}>All</button>
            </PanelHead>
            {activity.length === 0 ? (
              <Empty>No actions yet. Assignments, releases and breakdowns appear here.</Empty>
            ) : (
              <ul className="feed">
                {activity.slice(0, 6).map((a) => (
                  <li key={a.id}>
                    <span className="feed-time mono">{formatTime(a.time)}</span>
                    <Badge kind={a.kind}>{a.kind}</Badge>
                    <span className="feed-text">{a.text}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </>
  );
}
