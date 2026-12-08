import React from "react";
import { Badge, Empty, PanelHead, sortWaiting, waitLabel } from "./ui.jsx";

function MatchTags({ values, wanted }) {
  return (
    <span className="tags">
      {values.map((v) => (
        <span key={v} className={`tag ${wanted ? (v === wanted ? "tag-match" : "") : ""}`}>{v}</span>
      ))}
    </span>
  );
}

export default function AllocationView({
  waitingTrucks, docks, selectedTruck, selectedDockId, recommendation, pairCheck, waitEstimates,
  busy, onSelectTruck, onSelectDock, onAssign, onAutoAssign, onSmartAll,
}) {
  const queue = sortWaiting(waitingTrucks);
  const est = selectedTruck ? waitEstimates[selectedTruck.truck_id] : null;
  const recDock = recommendation?.recommended_dock || null;
  const canAssign = Boolean(selectedTruck && selectedDockId && pairCheck?.compatible !== false);

  return (
    <div className="alloc">
      <section className="panel alloc-queue">
        <PanelHead title="Waiting trucks" meta="Priority, then ETA" />
        {queue.length === 0 ? (
          <Empty>No trucks waiting.</Empty>
        ) : (
          <ul className="picker">
            {queue.map((t) => (
              <li key={t.truck_id}>
                <button
                  type="button"
                  className={`picker-item ${selectedTruck?.truck_id === t.truck_id ? "active" : ""}`}
                  aria-pressed={selectedTruck?.truck_id === t.truck_id}
                  onClick={() => onSelectTruck(t.truck_id)}
                >
                  <span className="picker-top">
                    <span className="mono strong">{t.truck_id}</span>
                    <Badge kind={t.priority} />
                  </span>
                  <span className="sub">{t.carrier} · ETA {t.eta}</span>
                  <span className="sub">{t.trailer_type} · {t.cargo_type}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="panel-actions">
          <button type="button" className="btn btn-primary btn-block" disabled={busy || queue.length === 0} onClick={onAutoAssign}>
            Auto-Assign Next
          </button>
          <button type="button" className="btn btn-block" disabled={busy || queue.length === 0} onClick={onSmartAll}>
            Smart Allocate All
          </button>
          <p className="sub">Auto-Assign places the highest-priority truck on its best compatible dock. Smart Allocate All repeats that until nothing more fits.</p>
        </div>
      </section>

      <div className="stack">
        {!selectedTruck ? (
          <section className="panel"><Empty>Select a waiting truck to review dock options.</Empty></section>
        ) : (
          <>
            <section className="panel">
              <PanelHead title={`${selectedTruck.truck_id} · ${selectedTruck.carrier}`} meta={`${selectedTruck.operation} · ETA ${selectedTruck.eta} · est. wait ${waitLabel(est)}`}>
                <Badge kind={selectedTruck.priority} />
              </PanelHead>
              <dl className="facts">
                <div><dt>Trailer</dt><dd>{selectedTruck.trailer_type}</dd></div>
                <div><dt>Cargo</dt><dd>{selectedTruck.cargo_type}</dd></div>
                <div><dt>Service</dt><dd className="mono">{selectedTruck.service_mins ?? 40} min</dd></div>
                <div><dt>Projected dock</dt><dd className="mono">{est?.projected_dock || "—"}</dd></div>
              </dl>

              <div className={`explain ${recDock ? "ok" : "warn"}`}>
                <div className="explain-title">
                  {recDock ? `Recommended: ${recDock}${recommendation.recommended_zone ? ` (${recommendation.recommended_zone})` : ""}` : "No recommended dock"}
                </div>
                <div>{recommendation?.reason || "Recommendation unavailable."}</div>
              </div>
            </section>

            <section className="panel">
              <PanelHead title="Dock options" meta="Select an available dock for manual assignment. Highlighted tags match this truck." />
              <div className="table-wrap">
                <table className="tbl">
                  <thead>
                    <tr><th scope="col"><span className="sr-only">Select</span></th><th scope="col">Dock</th><th scope="col">Status</th><th scope="col">Trailers</th><th scope="col">Cargo</th><th scope="col">Fit</th></tr>
                  </thead>
                  <tbody>
                    {docks.map((d) => {
                      const available = d.status === "Available";
                      const trailerOk = d.supported_types.includes(selectedTruck.trailer_type);
                      const cargoOk = d.supported_cargo.includes(selectedTruck.cargo_type);
                      let fit;
                      if (!available) fit = <span className="sub">Not available ({d.status.toLowerCase()})</span>;
                      else if (!trailerOk) fit = <span className="warn-text">Incompatible trailer</span>;
                      else if (!cargoOk) fit = <span className="warn-text">Incompatible cargo</span>;
                      else if (d.dock_id === recDock) fit = <span className="ok-text strong">Compatible · recommended</span>;
                      else fit = <span className="ok-text">Compatible</span>;
                      return (
                        <tr key={d.dock_id} className={`${!available ? "muted-row" : ""} ${selectedDockId === d.dock_id ? "picked" : ""}`}>
                          <td>
                            <input
                              type="radio"
                              name="dock-choice"
                              aria-label={`Select ${d.dock_id}`}
                              disabled={!available}
                              checked={selectedDockId === d.dock_id}
                              onChange={() => onSelectDock(d.dock_id)}
                            />
                          </td>
                          <td><div className="mono strong">{d.dock_id}</div><div className="sub">{d.zone}</div></td>
                          <td><Badge kind={d.status} /></td>
                          <td><MatchTags values={d.supported_types} wanted={selectedTruck.trailer_type} /></td>
                          <td><MatchTags values={d.supported_cargo} wanted={selectedTruck.cargo_type} /></td>
                          <td>{fit}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {pairCheck && selectedDockId && (
                <div className={`explain ${pairCheck.compatible ? "ok" : "warn"}`}>
                  <div className="explain-title">{pairCheck.compatible ? "Selected pair is compatible" : "Selected pair is incompatible"}</div>
                  <div>{pairCheck.reason}</div>
                </div>
              )}

              <div className="panel-actions row">
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={busy || !canAssign}
                  onClick={() => onAssign(selectedTruck.truck_id, selectedDockId)}
                >
                  Assign {selectedTruck.truck_id}{selectedDockId ? ` to ${selectedDockId}` : ""}
                </button>
                {!selectedDockId && <span className="sub">No available dock to select.</span>}
                {pairCheck?.compatible === false && <span className="sub">The allocation engine rejects incompatible assignments.</span>}
              </div>
            </section>
          </>
        )}

        <section className="panel rules">
          <PanelHead title="Allocation rules" />
          <ol>
            <li>Waiting trucks are ranked Urgent, then Standard, then Low; ties break on ETA, then truck ID.</li>
            <li>A dock must support both the trailer type and the cargo type.</li>
            <li>Among compatible docks, the most specialized one is chosen so multi-purpose docks stay free.</li>
            <li>Manual assignments are validated by the same engine before they are applied.</li>
          </ol>
        </section>
      </div>
    </div>
  );
}
