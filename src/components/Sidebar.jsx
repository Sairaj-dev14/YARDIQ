import React from "react";
import { Icon } from "./ui.jsx";

export const VIEWS = [
  { id: "overview", label: "Overview", icon: "overview" },
  { id: "docks", label: "Docks", icon: "docks" },
  { id: "queue", label: "Truck Queue", short: "Queue", icon: "queue" },
  { id: "allocation", label: "Smart Allocation", short: "Allocate", icon: "allocate" },
  { id: "analytics", label: "Analytics", icon: "analytics" },
  { id: "activity", label: "Activity", icon: "activity" },
];

export default function Sidebar({ view, onNavigate, counts, dataSource, sourceDetail }) {
  return (
    <aside className="rail" aria-label="Yard navigation">
      <div className="rail-brand">
        <div className="rail-logo" aria-hidden="true">YQ</div>
        <div className="rail-brand-text">
          <strong>YARDIQ</strong>
          <span>Yard Alpha-01</span>
        </div>
      </div>

      <nav className="rail-nav" aria-label="Primary">
        {VIEWS.map((item) => {
          const count = counts[item.id];
          return (
            <button
              key={item.id}
              type="button"
              className={`rail-link ${view === item.id ? "active" : ""}`}
              aria-current={view === item.id ? "page" : undefined}
              onClick={() => onNavigate(item.id)}
            >
              <Icon name={item.icon} size={18} />
              <span className="rail-label">{item.label}</span>
              <span className="rail-label-short">{item.short || item.label}</span>
              {count ? <span className={`rail-count ${count.tone || ""}`}>{count.value}</span> : null}
            </button>
          );
        })}
      </nav>

      <div className="rail-foot">
        <div className="rail-foot-label">Data source</div>
        <div className="rail-foot-value">{dataSource}</div>
        <div className="rail-foot-detail" title={sourceDetail}>{sourceDetail}</div>
      </div>
    </aside>
  );
}
