import React from "react";

export default function DockGrid({
  docks,
  trucksById,
  busy,
  onRelease,
  onMaintenance,
  onRestore,
}) {
  return (
    <section className="panel">
      <h2 className="panel-title">Dock Availability &amp; Status</h2>
      <div className="dock-grid">
        {docks.map((dock) => {
          const assignedTruck = dock.assigned_truck ? trucksById[dock.assigned_truck] : null;
          return (
            <article key={dock.dock_id} className={`dock-card status-${dock.status}`}>
              <div>
                <div className="dock-card-top">
                  <span className="dock-id">
                    {dock.dock_id} · {dock.zone}
                  </span>
                  <span className={`badge badge-${dock.status}`}>{dock.status}</span>
                </div>

                <div className="dock-meta" style={{ marginTop: "0.55rem" }}>
                  <div>
                    <strong>Trailers:</strong> {dock.supported_types.join(", ")}
                  </div>
                  <div>
                    <strong>Cargo:</strong> {dock.supported_cargo.join(", ")}
                  </div>
                  {assignedTruck ? (
                    <>
                      <div>
                        <strong>Assigned:</strong> {assignedTruck.truck_id} ({assignedTruck.carrier})
                      </div>
                      <div>
                        <strong>Load:</strong> {assignedTruck.trailer_type} · {assignedTruck.cargo_type} ·{" "}
                        {assignedTruck.priority}
                      </div>
                      <div>
                        <strong>Est. Remaining:</strong> {dock.remaining_mins ?? 0} min
                      </div>
                      <div>
                        <strong>Why:</strong> {assignedTruck.allocation_reason || "Manual assignment"}
                      </div>
                    </>
                  ) : (
                    <div>
                      <strong>Assigned:</strong> None
                    </div>
                  )}
                </div>
              </div>

              <div className="dock-actions">
                {dock.status === "Occupied" && (
                  <>
                    <button
                      type="button"
                      className="btn"
                      disabled={busy}
                      onClick={() => onRelease(dock.dock_id, true)}
                    >
                      Complete
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={busy}
                      onClick={() => onRelease(dock.dock_id, false)}
                    >
                      Re-queue
                    </button>
                  </>
                )}
                {dock.status === "Available" && (
                  <button
                    type="button"
                    className="btn"
                    disabled={busy}
                    onClick={() => onMaintenance(dock.dock_id, true)}
                  >
                    Set Maintenance
                  </button>
                )}
                {(dock.status === "Maintenance" || dock.status === "Breakdown") && (
                  <button
                    type="button"
                    className="btn"
                    disabled={busy}
                    onClick={() => onRestore(dock.dock_id)}
                  >
                    {dock.status === "Breakdown" ? "Restore from Breakdown" : "Restore Available"}
                  </button>
                )}
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
