import React from "react";
import FcfsComparison from "./FcfsComparison.jsx";
import { KpiStrip } from "./Overview.jsx";
import { Badge, Empty, PanelHead, sortWaiting } from "./ui.jsx";

export default function AnalyticsView({ kpis, comparison, docks, waitingTrucks, waitEstimates }) {
  const yq = comparison?.yardiq;
  const total = docks.length || 1;
  const segs = ["Occupied", "Available", "Maintenance", "Breakdown"].map((s) => ({
    s,
    n: docks.filter((d) => d.status === s).length,
  }));
  const rows = sortWaiting(waitingTrucks).map((t) => ({ t, e: waitEstimates[t.truck_id] }));
  const maxWait = Math.max(1, ...rows.map((r) => (r.e && r.e.est_wait_mins != null ? r.e.est_wait_mins : 0)));

  return (
    <>
      <KpiStrip
        items={[
          { label: "Avg wait (est.)", value: `${kpis.avg_wait_mins} min`, sub: "waiting queue, YARDIQ rules" },
          { label: "Urgent avg wait (est.)", value: `${kpis.urgent_avg_wait_mins} min`, sub: `${kpis.urgent_waiting} urgent waiting` },
          { label: "Max wait (est.)", value: `${yq ? yq.max_wait_mins : 0} min`, sub: "longest in queue" },
          { label: "Avg turnaround (est.)", value: `${yq ? yq.avg_turnaround_mins : 0} min`, sub: "wait + service" },
          { label: "Dock utilization", value: `${kpis.utilization_pct}%`, sub: "current, not historical" },
        ]}
      />

      <div className="grid-2">
        <section className="panel">
          <PanelHead title="Estimated wait by truck" meta="Waiting trucks under YARDIQ ordering. Estimates." />
          {rows.length === 0 ? (
            <Empty>No trucks waiting.</Empty>
          ) : (
            <ul className="hbars">
              {rows.map(({ t, e }) => {
                const blocked = !e || e.est_wait_mins == null;
                return (
                  <li key={t.truck_id}>
                    <span className="hb-id mono">{t.truck_id}</span>
                    <Badge kind={t.priority} />
                    <span className="bar"><i className="bar-yardiq" style={{ width: blocked ? 0 : `${(e.est_wait_mins / maxWait) * 100}%` }} /></span>
                    <span className="mono hb-val">{blocked ? "Blocked" : `${e.est_wait_mins} min`}</span>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="panel">
          <PanelHead title="Dock status mix" meta={`${docks.length} docks, current snapshot`} />
          <div className="stacked" role="img" aria-label="Dock status distribution">
            {segs.filter((x) => x.n > 0).map((x) => (
              <span key={x.s} className={`seg seg-${x.s.toLowerCase()}`} style={{ width: `${(x.n / total) * 100}%` }} title={`${x.s}: ${x.n}`} />
            ))}
          </div>
          <div className="legend">
            {segs.map((x) => (
              <span key={x.s}><i className={`dot dot-${x.s.toLowerCase()}`} />{x.s} {x.n}</span>
            ))}
          </div>
          <p className="panel-foot flush">
            Utilization = occupied docks ÷ operational docks (excludes maintenance and breakdown). It reflects the current moment only; the backend keeps no history.
          </p>
        </section>
      </div>

      <FcfsComparison comparison={comparison} />
    </>
  );
}
