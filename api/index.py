"""Vercel Python serverless API wrapping yard_logic.py without persistent local storage."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from yard_logic import (  # noqa: E402
    CARGO_TYPES,
    OPERATIONS,
    PRIORITIES,
    SAMPLE_CSV_TEMPLATE,
    TRAILER_TYPES,
    TRUCK_STATUSES,
    add_truck_arrival,
    assign_truck_to_dock,
    auto_assign_next_truck,
    compare_fcfs_vs_yardiq,
    compute_kpis,
    estimate_wait_times,
    get_initial_state,
    is_dock_compatible,
    parse_trucks_csv,
    recommend_dock_for_truck,
    release_dock,
    restore_dock,
    set_dock_maintenance,
    simulate_dock_breakdown,
    smart_allocate_all,
)

app = FastAPI(title="YARDIQ API", version="1.0.0")


class YardStatePayload(BaseModel):
    trucks: list[dict[str, Any]] | None = None
    docks: list[dict[str, Any]] | None = None


class AllocateRequest(YardStatePayload):
    truck_id: str = Field(..., min_length=1)
    dock_id: str = Field(..., min_length=1)


class DockActionRequest(YardStatePayload):
    dock_id: str = Field(..., min_length=1)


class ReleaseDockRequest(DockActionRequest):
    mark_completed: bool = True


class MaintenanceRequest(DockActionRequest):
    maintenance: bool


class AddTruckRequest(YardStatePayload):
    truck_id: str = ""
    carrier: str = ""
    trailer_type: str = "Dry Van"
    cargo_type: str = "General Freight"
    operation: str = "Inbound"
    priority: str = "Standard"
    eta: str = ""
    service_mins: int = 40
    notes: str = ""


class CsvUploadRequest(BaseModel):
    csv_text: str = ""
    filename: str = "uploaded.csv"


def _resolve_state(payload: YardStatePayload | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return deep copies of client-supplied yard state or fall back to initial sample data."""
    default_trucks, default_docks = get_initial_state()
    if payload is None:
        return default_trucks, default_docks

    trucks = deepcopy(payload.trucks) if payload.trucks is not None else default_trucks
    docks = deepcopy(payload.docks) if payload.docks is not None else default_docks
    if not isinstance(trucks, list) or not isinstance(docks, list) or len(docks) == 0:
        raise HTTPException(status_code=400, detail="Invalid yard state: docks must be a non-empty list.")
    return trucks, docks


def _build_recommendations(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Compute recommended dock and selection explanation for every waiting truck."""
    recs: dict[str, dict[str, Any]] = {}
    for truck in trucks:
        if truck.get("status") != "Waiting":
            continue
        rec_dock, reason = recommend_dock_for_truck(truck, docks)
        recs[truck["truck_id"]] = {
            "recommended_dock": rec_dock["dock_id"] if rec_dock else None,
            "recommended_zone": rec_dock["zone"] if rec_dock else None,
            "reason": reason,
        }
    return recs


def _build_response(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
    *,
    ok: bool = True,
    message: str = "",
    events: list[str] | None = None,
    data_source: str | None = None,
    source_detail: str | None = None,
) -> dict[str, Any]:
    """Assemble full computed yard snapshot response reusing yard_logic analytics."""
    response: dict[str, Any] = {
        "ok": ok,
        "message": message,
        "events": events or [],
        "trucks": trucks,
        "docks": docks,
        "kpis": compute_kpis(trucks, docks),
        "wait_estimates": estimate_wait_times(trucks, docks),
        "comparison": compare_fcfs_vs_yardiq(trucks, docks),
        "recommendations": _build_recommendations(trucks, docks),
        "options": {
            "trailer_types": TRAILER_TYPES,
            "cargo_types": CARGO_TYPES,
            "operations": OPERATIONS,
            "priorities": PRIORITIES,
            "truck_statuses": TRUCK_STATUSES,
        },
    }
    if data_source is not None:
        response["data_source"] = data_source
    if source_detail is not None:
        response["source_detail"] = source_detail
    return response


@app.get("/api/health")
def health() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "engine": "yard_logic", "mode": "stateless"}


@app.get("/api/initial")
def get_initial() -> dict[str, Any]:
    """Return initial simulated sample dataset and computed analytics."""
    trucks, docks = get_initial_state()
    return _build_response(
        trucks,
        docks,
        message="Loaded built-in simulated sample data.",
        data_source="SIMULATED",
        source_detail="Built-in Sample",
    )


@app.post("/api/reset")
def reset_state() -> dict[str, Any]:
    """Reset yard state to built-in simulated sample data."""
    trucks, docks = get_initial_state()
    return _build_response(
        trucks,
        docks,
        message="Yard reset to built-in simulated sample data.",
        data_source="SIMULATED",
        source_detail="Built-in Sample",
    )


@app.post("/api/state/evaluate")
def evaluate_state(payload: YardStatePayload) -> dict[str, Any]:
    """Recompute KPIs, wait estimates, recommendations, and FCFS comparison for supplied state."""
    trucks, docks = _resolve_state(payload)
    return _build_response(trucks, docks)


@app.post("/api/allocate")
def allocate_manual(payload: AllocateRequest) -> dict[str, Any]:
    """Manually assign a waiting truck to a selected dock after compatibility validation."""
    trucks, docks = _resolve_state(payload)
    ok, msg = assign_truck_to_dock(trucks, docks, payload.truck_id, payload.dock_id)
    return _build_response(trucks, docks, ok=ok, message=msg, events=[msg] if ok else [])


@app.post("/api/auto-assign")
def auto_assign(payload: YardStatePayload) -> dict[str, Any]:
    """Assign the highest-priority waiting truck to the tightest-fit compatible dock."""
    trucks, docks = _resolve_state(payload)
    ok, msg = auto_assign_next_truck(trucks, docks)
    return _build_response(trucks, docks, ok=ok, message=msg, events=[msg] if ok else [])


@app.post("/api/smart-allocate")
def smart_allocate(payload: YardStatePayload) -> dict[str, Any]:
    """Allocate as many waiting trucks as possible by priority, ETA, and cargo/trailer fit."""
    trucks, docks = _resolve_state(payload)
    ok, msg, events = smart_allocate_all(trucks, docks)
    return _build_response(trucks, docks, ok=ok, message=msg, events=events)


@app.post("/api/release")
def release(payload: ReleaseDockRequest) -> dict[str, Any]:
    """Release an occupied dock, marking its truck Completed or returning it to Waiting."""
    trucks, docks = _resolve_state(payload)
    ok, msg = release_dock(trucks, docks, payload.dock_id, mark_completed=payload.mark_completed)
    return _build_response(trucks, docks, ok=ok, message=msg, events=[msg] if ok else [])


@app.post("/api/maintenance")
def maintenance(payload: MaintenanceRequest) -> dict[str, Any]:
    """Toggle a dock between Available and Maintenance."""
    trucks, docks = _resolve_state(payload)
    ok, msg = set_dock_maintenance(docks, payload.dock_id, maintenance=payload.maintenance)
    return _build_response(trucks, docks, ok=ok, message=msg, events=[msg] if ok else [])


@app.post("/api/breakdown")
def breakdown(payload: DockActionRequest) -> dict[str, Any]:
    """Simulate a dock breakdown, displace any assigned truck, and auto-reschedule."""
    trucks, docks = _resolve_state(payload)
    ok, msg, events = simulate_dock_breakdown(trucks, docks, payload.dock_id)
    return _build_response(trucks, docks, ok=ok, message=msg, events=events)


@app.post("/api/restore")
def restore(payload: DockActionRequest) -> dict[str, Any]:
    """Restore a Breakdown or Maintenance dock back to Available."""
    trucks, docks = _resolve_state(payload)
    ok, msg = restore_dock(docks, payload.dock_id)
    return _build_response(trucks, docks, ok=ok, message=msg, events=[msg] if ok else [])


@app.post("/api/trucks")
def create_truck(payload: AddTruckRequest) -> dict[str, Any]:
    """Validate and add a new truck arrival to the Waiting queue."""
    trucks, docks = _resolve_state(payload)
    ok, msg = add_truck_arrival(
        trucks,
        truck_id=payload.truck_id,
        carrier=payload.carrier,
        trailer_type=payload.trailer_type,
        operation=payload.operation,
        priority=payload.priority,
        eta=payload.eta,
        cargo_type=payload.cargo_type,
        service_mins=payload.service_mins,
        notes=payload.notes,
    )
    return _build_response(trucks, docks, ok=ok, message=msg, events=[msg] if ok else [])


@app.post("/api/csv")
def upload_csv(payload: CsvUploadRequest) -> dict[str, Any]:
    """Parse and validate uploaded CSV arrivals; fall back to built-in sample data on error."""
    parsed_trucks, errors = parse_trucks_csv(payload.csv_text)
    if parsed_trucks and not errors:
        _, fresh_docks = get_initial_state()
        for dock in fresh_docks:
            if dock["status"] == "Occupied":
                dock["status"] = "Available"
                dock["assigned_truck"] = None
                dock["remaining_mins"] = 0
        return _build_response(
            parsed_trucks,
            fresh_docks,
            ok=True,
            message=f"Loaded {len(parsed_trucks)} truck(s) from user-uploaded CSV '{payload.filename}'.",
            events=[f"CSV loaded: {payload.filename} ({len(parsed_trucks)} trucks)."],
            data_source="USER CSV",
            source_detail=payload.filename,
        )

    trucks, docks = get_initial_state()
    err_preview = "; ".join(errors[:3]) if errors else "Empty CSV"
    return _build_response(
        trucks,
        docks,
        ok=False,
        message=f"CSV rejected ({err_preview}). Reverted to built-in sample fallback.",
        events=errors[:5],
        data_source="SIMULATED",
        source_detail="Built-in Sample Fallback (CSV Error)",
    )


@app.get("/api/csv/sample", response_class=PlainTextResponse)
def download_sample_csv() -> PlainTextResponse:
    """Serve the downloadable sample arrivals CSV template."""
    return PlainTextResponse(
        content=SAMPLE_CSV_TEMPLATE,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="yardiq_sample_arrivals.csv"'},
    )


@app.post("/api/check-compatibility")
def check_compatibility(payload: AllocateRequest) -> dict[str, Any]:
    """Check trailer + cargo compatibility for a selected truck and dock."""
    trucks, docks = _resolve_state(payload)
    truck = next((t for t in trucks if t["truck_id"] == payload.truck_id), None)
    dock = next((d for d in docks if d["dock_id"] == payload.dock_id), None)
    if truck is None or dock is None:
        return {"compatible": False, "reason": "Truck or dock not found."}
    ok, reason = is_dock_compatible(truck, dock)
    return {"compatible": ok, "reason": reason}
