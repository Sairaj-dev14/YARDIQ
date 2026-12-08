import React, { useState } from "react";
import { Badge, Empty, PanelHead, formatTime } from "./ui.jsx";

const KINDS = [
  ["arrival", "Arrivals"],
  ["assignment", "Assignments"],
  ["release", "Releases"],
  ["maintenance", "Maintenance"],
  ["breakdown", "Breakdowns"],
  ["recovery", "Recovery"],
  ["alert", "Rejected"],
  ["system", "System"],
];

export default function ActivityView({ activity, onClear }) {
  const [active, setActive] = useState([]);
  const [confirmClear, setConfirmClear] = useState(false);
  const toggle = (k) => setActive((a) => (a.includes(k) ? a.filter((x) => x !== k) : [...a, k]));
  const shown = active.length ? activity.filter((a) => active.includes(a.kind)) : activity;

  return (
    <section className="panel">
      <PanelHead title="Activity history" meta="Recorded in this browser from backend responses. The API is stateless, so history is not stored server-side.">
        {confirmClear ? (
          <span className="confirm">
            <button
              type="button"
              className="btn btn-sm btn-danger"
              aria-label="Confirm clear activity history"
              disabled={activity.length === 0}
              onClick={() => {
                setConfirmClear(false);
                onClear();
              }}
            >
              Confirm clear
            </button>
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => setConfirmClear(false)}>
              Cancel
            </button>
          </span>
        ) : (
          <button
            type="button"
            className="btn btn-sm btn-ghost"
            disabled={activity.length === 0}
            onClick={() => setConfirmClear(true)}
          >
            Clear log
          </button>
        )}
      </PanelHead>
      <div className="filters">
        <div className="chipset">
          <span className="chipset-label">Type</span>
          {KINDS.map(([k, label]) => (
            <button
              key={k}
              type="button"
              className={`chip ${active.includes(k) ? "on" : ""}`}
              aria-pressed={active.includes(k)}
              onClick={() => toggle(k)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {shown.length === 0 ? (
        <Empty>{activity.length === 0 ? "No activity recorded yet." : "No entries match the selected types."}</Empty>
      ) : (
        <ol className="timeline">
          {shown.map((a) => (
            <li key={a.id} className={`tl tl-${a.kind}`}>
              <span className="tl-time mono">{formatTime(a.time)}</span>
              <span className="tl-dot" />
              <div className="tl-body">
                <Badge kind={a.kind}>{a.kind}</Badge>
                <span>{a.text}</span>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
