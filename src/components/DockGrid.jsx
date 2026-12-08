import React, { useState } from "react";
import { Badge, Empty, PanelHead } from "./ui.jsx";

function DockCard({ dock, truck, busy, hasWaiting, onRelease, onMaintenance, onRestore, onBreakdown, onAssignHere }) {
  const [confirming, setConfirming] = useState(false);
  const status = dock.status;

  return (
    <article className={`dock st-${status.toLowerCase()}`}>
      <header className="dock-head">
        <span className="dock-id mono">{dock.dock_id}</span>
        <Badge kind={status} />
      </header>

      <div className="dock-compat">
        <div>
          <span className="k">Trailers</span>
          <span className="tags">{dock.supported_types.map((t) => <span className="tag" key={t}>{t}</span>)}</span>
        </div>
        <div>
          <span className="k">Cargo</span>
          <span className="tags">{dock.supported_cargo.map((c) => <span className="tag" key={c}>{c}</span>)}</span>
        </div>
      </div>

      <div className="dock-body">
        {status === "Occupied" && truck ? (
          <>
            <div className="dock-truck">
              <span className="mono strong">{truck.truck_id}</span>
              <Badge kind={truck.priority} />
            </div>
            <div className="sub">{truck.carrier} · {truck.trailer_type} · {truck.cargo_type}</div>
            <div className="dock-remaining">
              <span className="k">Est. remaining</span>
              <span className="mono strong">{dock.remaining_mins ?? 0} min</span>
            </div>
            <div className="sub why">{truck.allocation_reason || "Manual assignment"}</div>
          </>
        ) : status === "Available" ? (
          <div className="sub">Open. {hasWaiting ? "Trucks are waiting." : "No trucks waiting."}</div>
        ) : status === "Maintenance" ? (
          <div className="sub">Planned maintenance. Excluded from allocation.</div>
        ) : status === "Breakdown" ? (
          <div className="sub">Breakdown. Excluded from allocation until restored.</div>
        ) : null}
      </div>

      <footer className="dock-actions">
        {status === "Occupied" && (
          <>
            <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => onRelease(dock.dock_id, true)}>Complete</button>
            <button type="button" className="btn btn-sm" disabled={busy} onClick={() => onRelease(dock.dock_id, false)}>Re-queue</button>
          </>
        )}
        {status === "Available" && (
          <>
            {hasWaiting && (
              <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => onAssignHere(dock.dock_id)}>Assign truck</button>
            )}
            <button type="button" className="btn btn-sm" disabled={busy} onClick={() => onMaintenance(dock.dock_id, true)}>Maintenance</button>
          </>
        )}
        {(status === "Maintenance" || status === "Breakdown") && (
          <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => onRestore(dock.dock_id)}>
            {status === "Breakdown" ? "Recover dock" : "Return to service"}
          </button>
        )}
        {status !== "Breakdown" && (
          confirming ? (
            <span className="confirm">
              <button
                type="button"
                className="btn btn-sm btn-danger"
                aria-label={`Confirm breakdown for ${dock.dock_id}`}
                disabled={busy}
                onClick={() => { setConfirming(false); onBreakdown(dock.dock_id); }}
              >
                Confirm breakdown
              </button>
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                aria-label={`Cancel breakdown for ${dock.dock_id}`}
                onClick={() => setConfirming(false)}
              >
                Cancel
              </button>
            </span>
          ) : (
            <button type="button" className="btn btn-sm btn-ghost-danger" disabled={busy} onClick={() => setConfirming(true)}>
              Report breakdown
            </button>
          )
        )}
      </footer>
    </article>
  );
}

export default function DockGrid({ docks, trucksById, busy, hasWaiting, onRelease, onMaintenance, onRestore, onBreakdown, onAssignHere }) {
  const zones = [];
  for (const d of docks) {
    let z = zones.find((x) => x.name === d.zone);
    if (!z) { z = { name: d.zone, docks: [] }; zones.push(z); }
    z.docks.push(d);
  }
  const counts = (s) => docks.filter((d) => d.status === s).length;

  return (
    <section className="panel">
      <PanelHead
        title="Dock layout"
        meta={`${docks.length} docks · ${counts("Available")} available · ${counts("Occupied")} occupied · ${counts("Maintenance")} maintenance · ${counts("Breakdown")} breakdown`}
      />
      {docks.length === 0 ? (
        <Empty>No docks configured.</Empty>
      ) : (
        <div className="zones">
        {zones.map((z) => (
          <div className="zone" key={z.name}>
            <h3 className="zone-title">{z.name}<span>{z.docks.length} dock{z.docks.length > 1 ? "s" : ""}</span></h3>
            <div className="dock-grid">
              {z.docks.map((dock) => (
                <DockCard
                  key={dock.dock_id}
                  dock={dock}
                  truck={dock.assigned_truck ? trucksById[dock.assigned_truck] : null}
                  busy={busy}
                  hasWaiting={hasWaiting}
                  onRelease={onRelease}
                  onMaintenance={onMaintenance}
                  onRestore={onRestore}
                  onBreakdown={onBreakdown}
                  onAssignHere={onAssignHere}
                />
              ))}
            </div>
          </div>
        ))}
        </div>
      )}
      <p className="panel-foot">
        Report breakdown marks the dock offline, returns any docked truck to the queue and reallocates automatically using the backend rules.
      </p>
    </section>
  );
}
