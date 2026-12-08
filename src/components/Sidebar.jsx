import React, { useState } from "react";

const INITIAL_FORM = {
  truck_id: "",
  carrier: "",
  trailer_type: "Dry Van",
  cargo_type: "General Freight",
  operation: "Inbound",
  priority: "Standard",
  eta: "10:00",
  service_mins: 40,
  notes: "",
};

export default function Sidebar({
  options,
  filters,
  onFilterChange,
  onCsvUpload,
  onReset,
  onAddTruck,
  busy,
}) {
  const [form, setForm] = useState(INITIAL_FORM);
  const [fileInputKey, setFileInputKey] = useState(0);

  function toggleListValue(field, value) {
    const current = filters[field];
    const next = current.includes(value)
      ? current.filter((item) => item !== value)
      : [...current, value];
    onFilterChange({ ...filters, [field]: next });
  }

  async function handleFileChange(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    await onCsvUpload(text, file.name);
  }

  async function handleResetClick() {
    setFileInputKey((k) => k + 1);
    await onReset();
  }

  async function handleAddSubmit(event) {
    event.preventDefault();
    const ok = await onAddTruck(form);
    if (ok) {
      setForm(INITIAL_FORM);
    }
  }

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <h2>YARDIQ Supervisor</h2>
        <p>Facility: Yard Alpha-01 · Local Rule Engine</p>
      </div>

      <section className="sidebar-section">
        <h3>Data Input (CSV / Sample Fallback)</h3>
        <div className="field-group">
          <label htmlFor="csv-upload">Upload Arrivals CSV</label>
          <input
            id="csv-upload"
            key={fileInputKey}
            type="file"
            accept=".csv,text/csv"
            className="input"
            disabled={busy}
            onChange={handleFileChange}
          />
          <span className="muted">
            Required: truck_id, carrier, trailer_type, operation, priority, eta (HH:MM)
          </span>
        </div>

        <a className="btn btn-full" href="/api/csv/sample" download="yardiq_sample_arrivals.csv">
          Download Sample CSV
        </a>
        <button type="button" className="btn btn-full" disabled={busy} onClick={handleResetClick}>
          Reset to Sample Data
        </button>
      </section>

      <section className="sidebar-section">
        <h3>Arrival Schedule Filters</h3>
        <div className="field-group">
          <label htmlFor="search-input">Search Truck ID or Carrier</label>
          <input
            id="search-input"
            className="input"
            type="text"
            placeholder="e.g. TRK-103 or Apex"
            value={filters.search}
            onChange={(e) => onFilterChange({ ...filters, search: e.target.value })}
          />
        </div>

        <div className="field-group">
          <label>Status</label>
          <div className="chip-grid">
            {options.truck_statuses.map((st) => (
              <button
                key={st}
                type="button"
                className={`chip-toggle ${filters.statuses.includes(st) ? "active" : ""}`}
                onClick={() => toggleListValue("statuses", st)}
              >
                {st}
              </button>
            ))}
          </div>
        </div>

        <div className="field-group">
          <label>Priority</label>
          <div className="chip-grid">
            {options.priorities.map((pr) => (
              <button
                key={pr}
                type="button"
                className={`chip-toggle ${filters.priorities.includes(pr) ? "active" : ""}`}
                onClick={() => toggleListValue("priorities", pr)}
              >
                {pr}
              </button>
            ))}
          </div>
        </div>

        <div className="field-group">
          <label>Trailer Type</label>
          <div className="chip-grid">
            {options.trailer_types.map((tr) => (
              <button
                key={tr}
                type="button"
                className={`chip-toggle ${filters.trailers.includes(tr) ? "active" : ""}`}
                onClick={() => toggleListValue("trailers", tr)}
              >
                {tr}
              </button>
            ))}
          </div>
        </div>

        <div className="field-group">
          <label>Cargo Type</label>
          <div className="chip-grid">
            {options.cargo_types.map((cg) => (
              <button
                key={cg}
                type="button"
                className={`chip-toggle ${filters.cargos.includes(cg) ? "active" : ""}`}
                onClick={() => toggleListValue("cargos", cg)}
              >
                {cg}
              </button>
            ))}
          </div>
        </div>
      </section>

      <section className="sidebar-section">
        <h3>Log Truck Arrival</h3>
        <form onSubmit={handleAddSubmit} className="field-group" style={{ gap: "0.55rem" }}>
          <div className="field-group">
            <label htmlFor="new-truck-id">Truck ID</label>
            <input
              id="new-truck-id"
              className="input"
              placeholder="TRK-108"
              value={form.truck_id}
              onChange={(e) => setForm({ ...form, truck_id: e.target.value })}
            />
          </div>
          <div className="field-group">
            <label htmlFor="new-carrier">Carrier</label>
            <input
              id="new-carrier"
              className="input"
              placeholder="NorthStar Freight"
              value={form.carrier}
              onChange={(e) => setForm({ ...form, carrier: e.target.value })}
            />
          </div>
          <div className="field-row">
            <div className="field-group">
              <label htmlFor="new-trailer">Trailer</label>
              <select
                id="new-trailer"
                className="select"
                value={form.trailer_type}
                onChange={(e) => setForm({ ...form, trailer_type: e.target.value })}
              >
                {options.trailer_types.map((tr) => (
                  <option key={tr} value={tr}>
                    {tr}
                  </option>
                ))}
              </select>
            </div>
            <div className="field-group">
              <label htmlFor="new-cargo">Cargo</label>
              <select
                id="new-cargo"
                className="select"
                value={form.cargo_type}
                onChange={(e) => setForm({ ...form, cargo_type: e.target.value })}
              >
                {options.cargo_types.map((cg) => (
                  <option key={cg} value={cg}>
                    {cg}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="field-row">
            <div className="field-group">
              <label htmlFor="new-priority">Priority</label>
              <select
                id="new-priority"
                className="select"
                value={form.priority}
                onChange={(e) => setForm({ ...form, priority: e.target.value })}
              >
                {options.priorities.map((pr) => (
                  <option key={pr} value={pr}>
                    {pr}
                  </option>
                ))}
              </select>
            </div>
            <div className="field-group">
              <label htmlFor="new-operation">Operation</label>
              <select
                id="new-operation"
                className="select"
                value={form.operation}
                onChange={(e) => setForm({ ...form, operation: e.target.value })}
              >
                {options.operations.map((op) => (
                  <option key={op} value={op}>
                    {op}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="field-row">
            <div className="field-group">
              <label htmlFor="new-eta">ETA (HH:MM)</label>
              <input
                id="new-eta"
                className="input"
                value={form.eta}
                onChange={(e) => setForm({ ...form, eta: e.target.value })}
              />
            </div>
            <div className="field-group">
              <label htmlFor="new-service">Service (min)</label>
              <input
                id="new-service"
                className="input"
                type="number"
                min={10}
                max={180}
                step={5}
                value={form.service_mins}
                onChange={(e) => setForm({ ...form, service_mins: Number(e.target.value) || 40 })}
              />
            </div>
          </div>

          <div className="field-group">
            <label htmlFor="new-notes">Notes</label>
            <input
              id="new-notes"
              className="input"
              placeholder="Optional load notes"
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
            />
          </div>

          <button type="submit" className="btn btn-primary btn-full" disabled={busy}>
            Add to Waiting Queue
          </button>
        </form>
      </section>
    </aside>
  );
}
