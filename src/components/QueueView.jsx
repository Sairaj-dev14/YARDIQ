import React, { useMemo, useState } from "react";
import { Badge, Empty, Icon, PanelHead, PRIORITY_RANK, waitLabel } from "./ui.jsx";

const INITIAL_FORM = {
  truck_id: "", carrier: "", trailer_type: "Dry Van", cargo_type: "General Freight",
  operation: "Inbound", priority: "Standard", eta: "10:00", service_mins: 40, notes: "",
};

const COLUMNS = [
  { key: "truck_id", label: "Truck" },
  { key: "priority", label: "Priority" },
  { key: "eta", label: "ETA" },
  { key: "est_wait", label: "Est. wait" },
  { key: "trailer_type", label: "Trailer" },
  { key: "cargo_type", label: "Cargo" },
  { key: "operation", label: "Op." },
  { key: "status", label: "Status" },
  { key: "dock", label: "Dock" },
];

function Chips({ label, values, selected, onToggle }) {
  return (
    <div className="chipset">
      <span className="chipset-label">{label}</span>
      {values.map((v) => (
        <button
          key={v}
          type="button"
          className={`chip ${selected.includes(v) ? "on" : ""}`}
          aria-pressed={selected.includes(v)}
          onClick={() => onToggle(v)}
        >
          {v}
        </button>
      ))}
    </div>
  );
}

export default function QueueView({
  trucks, options, waitEstimates, busy, dataSource, sourceDetail,
  onAddTruck, onCsvUpload, onReset, onAssign,
}) {
  const [filters, setFilters] = useState({ search: "", status: [], priority: [], trailer: [], cargo: [] });
  const [sort, setSort] = useState({ key: "default", dir: "asc" });
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(INITIAL_FORM);
  const [fileKey, setFileKey] = useState(0);
  const [confirmReset, setConfirmReset] = useState(false);

  const toggle = (field, value) =>
    setFilters((f) => ({
      ...f,
      [field]: f[field].includes(value) ? f[field].filter((x) => x !== value) : [...f[field], value],
    }));

  const rows = useMemo(() => {
    const q = filters.search.trim().toLowerCase();
    const pass = (list, v) => list.length === 0 || list.includes(v);
    const filtered = trucks.filter(
      (t) =>
        pass(filters.status, t.status) &&
        pass(filters.priority, t.priority) &&
        pass(filters.trailer, t.trailer_type) &&
        pass(filters.cargo, t.cargo_type) &&
        (!q || t.truck_id.toLowerCase().includes(q) || t.carrier.toLowerCase().includes(q))
    );
    if (sort.key === "default") return filtered;
    const val = (t) => {
      switch (sort.key) {
        case "priority": return PRIORITY_RANK[t.priority] ?? 9;
        case "est_wait": {
          const e = waitEstimates[t.truck_id];
          return t.status === "Waiting" && e && e.est_wait_mins !== null ? e.est_wait_mins : Number.POSITIVE_INFINITY;
        }
        case "dock": return t.assigned_dock || "";
        default: return String(t[sort.key] ?? "");
      }
    };
    const dir = sort.dir === "asc" ? 1 : -1;
    return [...filtered].sort((a, b) => {
      const x = val(a), y = val(b);
      if (x === y) return a.truck_id.localeCompare(b.truck_id);
      return (x > y ? 1 : -1) * dir;
    });
  }, [trucks, filters, sort, waitEstimates]);

  const activeFilters = filters.status.length + filters.priority.length + filters.trailer.length + filters.cargo.length + (filters.search ? 1 : 0);

  function headerClick(key) {
    setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }));
  }

  async function submit(e) {
    e.preventDefault();
    const parsedService = Number(form.service_mins);
    const payload = {
      ...form,
      service_mins: Number.isFinite(parsedService) ? Math.trunc(parsedService) : 40,
    };
    const ok = await onAddTruck(payload);
    if (ok) setForm(INITIAL_FORM);
  }

  async function fileChange(e) {
    const file = e.target.files?.[0];
    if (!file || busy) return;
    const text = await file.text();
    await onCsvUpload(text, file.name);
    setFileKey((k) => k + 1);
  }

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  return (
    <>
      <section className="panel">
        <PanelHead title="Arrivals intake" meta={`Source: ${dataSource} (${sourceDetail})`}>
          <button type="button" className="btn btn-sm btn-primary" onClick={() => setShowForm((s) => !s)}>
            <Icon name={showForm ? "close" : "plus"} size={14} /> {showForm ? "Close" : "Log arrival"}
          </button>
          <label className={`btn btn-sm file-upload ${busy ? "disabled" : ""}`}>
            <Icon name="upload" size={14} /> Upload CSV
            <input
              key={fileKey}
              type="file"
              accept=".csv,text/csv"
              className="sr-only"
              aria-label="Upload CSV arrivals file"
              disabled={busy}
              onChange={fileChange}
            />
          </label>
          <a className="btn btn-sm" href="/api/csv/sample" download="yardiq_sample_arrivals.csv">
            <Icon name="download" size={14} /> Sample CSV
          </a>
          {confirmReset ? (
            <span className="confirm">
              <button
                type="button"
                className="btn btn-sm btn-danger"
                aria-label="Confirm reset yard to sample data"
                disabled={busy}
                onClick={() => {
                  setConfirmReset(false);
                  onReset();
                }}
              >
                Confirm reset
              </button>
              <button type="button" className="btn btn-sm btn-ghost" onClick={() => setConfirmReset(false)}>
                Cancel
              </button>
            </span>
          ) : (
            <button type="button" className="btn btn-sm btn-ghost" disabled={busy} onClick={() => setConfirmReset(true)}>
              <Icon name="reset" size={14} /> Reset to sample
            </button>
          )}
        </PanelHead>
        <p className="panel-foot flush">
          CSV columns: truck_id, carrier, trailer_type, operation, priority, eta (HH:MM). An invalid file is rejected without modifying the active yard state.
        </p>

        {showForm && (
          <form className="form" onSubmit={submit}>
            <label>Truck ID<input className="input" placeholder="TRK-108" value={form.truck_id} onChange={set("truck_id")} /></label>
            <label>Carrier<input className="input" placeholder="Carrier name" value={form.carrier} onChange={set("carrier")} /></label>
            <label>Trailer
              <select className="select" value={form.trailer_type} onChange={set("trailer_type")}>
                {options.trailer_types.map((x) => <option key={x}>{x}</option>)}
              </select>
            </label>
            <label>Cargo
              <select className="select" value={form.cargo_type} onChange={set("cargo_type")}>
                {options.cargo_types.map((x) => <option key={x}>{x}</option>)}
              </select>
            </label>
            <label>Operation
              <select className="select" value={form.operation} onChange={set("operation")}>
                {options.operations.map((x) => <option key={x}>{x}</option>)}
              </select>
            </label>
            <label>Priority
              <select className="select" value={form.priority} onChange={set("priority")}>
                {options.priorities.map((x) => <option key={x}>{x}</option>)}
              </select>
            </label>
            <label>ETA (HH:MM)<input className="input mono" value={form.eta} onChange={set("eta")} /></label>
            <label>Service (min)
              <input
                className="input mono" type="number" min={10} max={1440} step={5} value={form.service_mins}
                onChange={(e) => setForm({ ...form, service_mins: e.target.value })}
              />
            </label>
            <label className="span-2">Notes<input className="input" placeholder="Optional load notes" value={form.notes} onChange={set("notes")} /></label>
            <div className="form-actions span-2">
              <button type="submit" className="btn btn-primary" disabled={busy}>Add to waiting queue</button>
            </div>
          </form>
        )}
      </section>

      <section className="panel">
        <PanelHead title="Truck queue" meta={`${rows.length} of ${trucks.length} trucks${activeFilters ? ` · ${activeFilters} filter(s)` : ""}`}>
          <input
            className="input search"
            type="search"
            placeholder="Search truck ID or carrier"
            aria-label="Search truck ID or carrier"
            value={filters.search}
            onChange={(e) => setFilters({ ...filters, search: e.target.value })}
          />
          {activeFilters > 0 && (
            <button type="button" className="btn btn-sm btn-ghost" onClick={() => setFilters({ search: "", status: [], priority: [], trailer: [], cargo: [] })}>
              Clear filters
            </button>
          )}
        </PanelHead>

        <div className="filters">
          <Chips label="Status" values={options.truck_statuses} selected={filters.status} onToggle={(v) => toggle("status", v)} />
          <Chips label="Priority" values={options.priorities} selected={filters.priority} onToggle={(v) => toggle("priority", v)} />
          <Chips label="Trailer" values={options.trailer_types} selected={filters.trailer} onToggle={(v) => toggle("trailer", v)} />
          <Chips label="Cargo" values={options.cargo_types} selected={filters.cargo} onToggle={(v) => toggle("cargo", v)} />
        </div>

        {rows.length === 0 ? (
          <Empty>No trucks match the current filters.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="tbl tbl-queue">
              <thead>
                <tr>
                  {COLUMNS.map((c) => (
                    <th key={c.key} scope="col" aria-sort={sort.key === c.key ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
                      <button type="button" className="th-btn" onClick={() => headerClick(c.key)}>
                        {c.label}
                        <span className={`th-arrow ${sort.key === c.key ? "on" : ""}`} aria-hidden="true">{sort.key === c.key ? (sort.dir === "asc" ? "↑" : "↓") : ""}</span>
                      </button>
                    </th>
                  ))}
                  <th scope="col">Projected / reason</th>
                  <th scope="col"><span className="sr-only">Action</span></th>
                </tr>
              </thead>
              <tbody>
                {rows.map((t) => {
                  const est = waitEstimates[t.truck_id];
                  const waiting = t.status === "Waiting";
                  return (
                    <tr key={t.truck_id}>
                      <td><div className="mono strong">{t.truck_id}</div><div className="sub">{t.carrier}</div></td>
                      <td><Badge kind={t.priority} /></td>
                      <td className="mono">{t.eta}</td>
                      <td className="mono">{waiting ? waitLabel(est) : t.status === "Docked" ? "Active" : "—"}</td>
                      <td>{t.trailer_type}</td>
                      <td>{t.cargo_type}</td>
                      <td>{t.operation}</td>
                      <td><Badge kind={t.status} /></td>
                      <td className="mono">{t.assigned_dock || "—"}</td>
                      <td className="reason">
                        {waiting ? (
                          <>
                            <span className="mono strong">{est?.projected_dock || "—"}</span>
                            <span className="sub"> {est?.reason}</span>
                          </>
                        ) : (
                          <span className="sub">{t.status === "Docked" ? t.allocation_reason || "Assigned to dock" : "Completed"}</span>
                        )}
                        {t.notes ? <div className="sub note">Note: {t.notes}</div> : null}
                      </td>
                      <td className="right">
                        {waiting && (
                          <button type="button" className="btn btn-sm" onClick={() => onAssign(t.truck_id)}>Assign…</button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <p className="panel-foot">Wait times and projected docks are estimates from the allocation engine, not live measurements.</p>
      </section>
    </>
  );
}
