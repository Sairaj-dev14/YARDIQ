import React from "react";
import { PanelHead } from "./ui.jsx";

function delta(val) {
  const n = Number(val || 0);
  return `${n > 0 ? "+" : ""}${n.toFixed(1)}`;
}

function PairBar({ label, fcfs, yardiq, unit = "min" }) {
  const max = Math.max(Number(fcfs) || 0, Number(yardiq) || 0, 1);
  return (
    <div className="pair">
      <div className="pair-label">{label}</div>
      <div className="pair-rows">
        <div className="pair-row">
          <span className="pair-name">FCFS</span>
          <span className="bar"><i className="bar-fcfs" style={{ width: `${(Number(fcfs) / max) * 100}%` }} /></span>
          <span className="mono pair-val">{fcfs} {unit}</span>
        </div>
        <div className="pair-row">
          <span className="pair-name">YARDIQ</span>
          <span className="bar"><i className="bar-yardiq" style={{ width: `${(Number(yardiq) / max) * 100}%` }} /></span>
          <span className="mono pair-val">{yardiq} {unit}</span>
        </div>
      </div>
    </div>
  );
}

export default function FcfsComparison({ comparison }) {
  if (!comparison) return null;
  const { fcfs, yardiq, urgent_wait_saved_mins, avg_wait_delta_mins } = comparison;

  return (
    <section className="panel">
      <PanelHead title="FCFS vs YARDIQ" meta="Estimated from a simulation of the current waiting queue. Not measured savings." />
      <div className="pairs">
        <PairBar label="Average wait" fcfs={fcfs.avg_wait_mins} yardiq={yardiq.avg_wait_mins} />
        <PairBar label="Urgent average wait" fcfs={fcfs.urgent_avg_wait_mins} yardiq={yardiq.urgent_avg_wait_mins} />
        <PairBar label="Maximum wait" fcfs={fcfs.max_wait_mins} yardiq={yardiq.max_wait_mins} />
        <PairBar label="Average turnaround" fcfs={fcfs.avg_turnaround_mins} yardiq={yardiq.avg_turnaround_mins} />
      </div>
      <p className="callout">
        Estimated difference vs FCFS: urgent trucks <strong className="mono">{delta(urgent_wait_saved_mins)} min</strong> saved, overall average{" "}
        <strong className="mono">{delta(avg_wait_delta_mins)} min</strong> saved. A value of 0 means the strategies produce the same estimate for this queue.
      </p>

      <div className="table-wrap">
        <table className="tbl">
          <thead>
            <tr>
              <th>Strategy</th><th>Scheduled</th><th>Unassignable</th><th>Avg wait</th><th>Urgent avg</th><th>Max wait</th><th>Avg turnaround</th>
            </tr>
          </thead>
          <tbody>
            {[["FCFS (ETA order)", fcfs], ["YARDIQ (priority + fit)", yardiq]].map(([name, m]) => (
              <tr key={name}>
                <td className="strong">{name}</td>
                <td className="mono">{m.scheduled_count}</td>
                <td className="mono">{m.unassignable_count}</td>
                <td className="mono">{m.avg_wait_mins}</td>
                <td className="mono">{m.urgent_avg_wait_mins}</td>
                <td className="mono">{m.max_wait_mins}</td>
                <td className="mono">{m.avg_turnaround_mins}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="panel-foot flush">All figures in minutes (estimated).</p>

      <details className="assumptions">
        <summary>Simulation assumptions and dispatch rules</summary>
        <ul>
          <li><strong>Service and remaining times:</strong> occupied docks clear after their modeled remaining minutes; waiting trucks use their service minutes (default 40).</li>
          <li><strong>Simplified flow:</strong> no gate check-in delay, no yard transit time, and no interruptions unless a breakdown is triggered.</li>
          <li><strong>YARDIQ ordering:</strong> priority (Urgent, Standard, Low), then ETA, then truck ID, matched to the tightest-fit compatible dock.</li>
          <li><strong>FCFS ordering:</strong> ETA, then truck ID, matched to the earliest-free compatible dock.</li>
          <li><strong>No external telemetry:</strong> computed deterministically by the Python engine, with no GPS or carrier feeds.</li>
        </ul>
      </details>
    </section>
  );
}
