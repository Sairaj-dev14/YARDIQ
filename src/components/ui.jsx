import React from "react";

export const PRIORITY_RANK = { Urgent: 0, Standard: 1, Low: 2 };

export function slug(value) {
  return String(value || "").toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

export function Badge({ kind, children }) {
  return <span className={`badge b-${slug(kind)}`}>{children ?? kind}</span>;
}

const ICONS = {
  overview: "M3 3h7v7H3zM14 3h7v4h-7zM14 11h7v10h-7zM3 14h7v7H3z",
  docks: "M3 20V8l9-5 9 5v12M7 20v-7h10v7M7 16h10",
  queue: "M4 6h16M4 12h16M4 18h10",
  allocate: "M5 12h14M13 6l6 6-6 6M5 5v14",
  analytics: "M4 20V10M10 20V4M16 20v-8M22 20H2",
  activity: "M3 12h4l3-8 4 16 3-8h4",
  plus: "M12 5v14M5 12h14",
  upload: "M12 16V4M7 9l5-5 5 5M4 20h16",
  download: "M12 4v12M7 11l5 5 5-5M4 20h16",
  reset: "M4 12a8 8 0 1 0 3-6.2M4 4v5h5",
  close: "M6 6l12 12M18 6L6 18",
  warn: "M12 3l10 18H2zM12 10v5M12 18v.5",
  check: "M5 12l5 5 9-10",
  sort: "M8 4v16M4 8l4-4 4 4M16 20V4M12 16l4 4 4-4",
};

export function Icon({ name, size = 16 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={ICONS[name] || ICONS.overview} />
    </svg>
  );
}

export function PanelHead({ title, meta, children }) {
  return (
    <div className="panel-head">
      <div>
        <h2>{title}</h2>
        {meta && <p className="panel-meta">{meta}</p>}
      </div>
      {children && <div className="panel-tools">{children}</div>}
    </div>
  );
}

export function Empty({ children }) {
  return <div className="empty">{children}</div>;
}

export function sortWaiting(trucks) {
  return [...trucks].sort(
    (a, b) =>
      (PRIORITY_RANK[a.priority] ?? 9) - (PRIORITY_RANK[b.priority] ?? 9) ||
      String(a.eta).localeCompare(String(b.eta)) ||
      a.truck_id.localeCompare(b.truck_id)
  );
}

export function waitLabel(est) {
  if (!est) return "—";
  if (est.est_wait_mins === null || est.est_wait_mins === undefined) return "Blocked";
  return `${est.est_wait_mins} min`;
}

export function formatTime(iso) {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  } catch {
    return "";
  }
}
