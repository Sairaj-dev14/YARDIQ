import React from "react";

function formatDelta(val) {
  const num = Number(val || 0);
  return `${num >= 0 ? "+" : ""}${num.toFixed(1)}`;
}

export default function FcfsComparison({ comparison }) {
  if (!comparison) return null;
  const { fcfs, yardiq, urgent_wait_saved_mins, avg_wait_delta_mins } = comparison;

  return (
    <section className="panel">
      <h2 className="panel-title">FCFS vs YARDIQ Dispatch Comparison (Simulated Estimate)</h2>

      <div className="comp-metrics">
        <div className="kpi-card">
          <div className="kpi-label">Est. Urgent Avg Wait</div>
          <div className="kpi-value">{yardiq.urgent_avg_wait_mins} min</div>
          <div className="kpi-sub">
            {formatDelta(urgent_wait_saved_mins)} min est. diff vs FCFS ({fcfs.urgent_avg_wait_mins} min)
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Est. Overall Avg Wait</div>
          <div className="kpi-value">{yardiq.avg_wait_mins} min</div>
          <div className="kpi-sub">
            {formatDelta(avg_wait_delta_mins)} min est. diff vs FCFS ({fcfs.avg_wait_mins} min)
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Est. Max Queue Wait</div>
          <div className="kpi-value">{yardiq.max_wait_mins} min</div>
          <div className="kpi-sub">FCFS est. max: {fcfs.max_wait_mins} min</div>
        </div>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Strategy</th>
              <th>Scheduled</th>
              <th>Unassignable</th>
              <th>Est. Avg Wait (min)</th>
              <th>Est. Urgent Avg Wait (min)</th>
              <th>Est. Max Wait (min)</th>
              <th>Est. Avg Turnaround (min)</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>FCFS (Arrival ETA Order)</td>
              <td className="mono">{fcfs.scheduled_count}</td>
              <td className="mono">{fcfs.unassignable_count}</td>
              <td className="mono">{fcfs.avg_wait_mins}</td>
              <td className="mono">{fcfs.urgent_avg_wait_mins}</td>
              <td className="mono">{fcfs.max_wait_mins}</td>
              <td className="mono">{fcfs.avg_turnaround_mins}</td>
            </tr>
            <tr>
              <td>YARDIQ (Priority + Cargo/Dock Fit)</td>
              <td className="mono">{yardiq.scheduled_count}</td>
              <td className="mono">{yardiq.unassignable_count}</td>
              <td className="mono">{yardiq.avg_wait_mins}</td>
              <td className="mono">{yardiq.urgent_avg_wait_mins}</td>
              <td className="mono">{yardiq.max_wait_mins}</td>
              <td className="mono">{yardiq.avg_turnaround_mins}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div className="muted">
        Disclaimer: Wait times and time-saving figures above are modeled estimates, not guaranteed real-world savings.
      </div>

      <details className="assumptions">
        <summary>Simulation Assumptions &amp; Dispatch Rules</summary>
        <ul>
          <li>
            <strong>Service &amp; Remaining Times:</strong> Currently occupied docks are assumed to clear after their modeled{" "}
            <code>remaining_mins</code>; waiting trucks use user-provided or default (40 min) <code>service_mins</code>.
          </li>
          <li>
            <strong>Simplified Yard Flow:</strong> Assumes zero gate check-in delay, zero yard spotting transit time, and uninterrupted loading/unloading unless a dock breakdown is triggered.
          </li>
          <li>
            <strong>YARDIQ Ordering:</strong> Waiting trucks are ordered strictly by Priority (Urgent &gt; Standard &gt; Low), then ETA, then Truck ID, and matched to the tightest-fit compatible dock to preserve versatile docks.
          </li>
          <li>
            <strong>FCFS Ordering:</strong> Waiting trucks are ordered strictly by ETA, then Truck ID, and matched to the earliest-free compatible dock.
          </li>
          <li>
            <strong>No External Telemetry:</strong> All calculations execute deterministically in local/serverless Python logic without external GPS or live carrier APIs.
          </li>
        </ul>
      </details>
    </section>
  );
}
