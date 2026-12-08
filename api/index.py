"""Vercel Python serverless API wrapping yard_logic.py without persistent local storage."""

from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
import sys
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field, field_validator

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from yard_logic import (  # noqa: E402
    CARGO_TYPES,
    MAX_CSV_BYTES,
    OPERATIONS,
    PRIORITIES,
    SAMPLE_CSV_TEMPLATE,
    TRAILER_TYPES,
    TRUCK_STATUSES,
    _simulate_queue_schedule,
    add_truck_arrival,
    assign_truck_to_dock,
    auto_assign_next_truck,
    compare_fcfs_vs_yardiq,
    compute_kpis,
    get_initial_state,
    is_dock_compatible,
    parse_trucks_csv,
    recommend_dock_for_truck,
    release_dock,
    restore_dock,
    set_dock_maintenance,
    simulate_dock_breakdown,
    smart_allocate_all,
    validate_yard_state,
)

MAX_STATE_TRUCKS = 1000
MAX_STATE_DOCKS = 200
MAX_REQUEST_BYTES = 1024 * 1024
MAX_FILENAME_LEN = 120

_DEFAULT_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
_env_origins = os.getenv("YARDIQ_CORS_ORIGINS", "")
_CORS_ORIGINS = (
    [origin.strip() for origin in _env_origins.split(",") if origin.strip()]
    if _env_origins.strip()
    else _DEFAULT_CORS_ORIGINS
)

app = FastAPI(title="YARDIQ API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def security_and_size_middleware(request: Request, call_next: Any) -> Any:
    """Enforce request body size bounds and attach defensive HTTP security headers."""
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_REQUEST_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={
                        "ok": False,
                        "message": "Request payload exceeds maximum allowed size (1 MB).",
                        "detail": "Request payload exceeds maximum allowed size (1 MB).",
                    },
                )
        except ValueError:
            return JSONResponse(
                status_code=400,
                content={
                    "ok": False,
                    "message": "Invalid Content-Length header.",
                    "detail": "Invalid Content-Length header.",
                },
            )

    if request.method in ("POST", "PUT", "PATCH"):
        body = await request.body()
        if len(body) > MAX_REQUEST_BYTES:
            return JSONResponse(
                status_code=413,
                content={
                    "ok": False,
                    "message": "Request payload exceeds maximum allowed size (1 MB).",
                    "detail": "Request payload exceeds maximum allowed size (1 MB).",
                },
            )

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path != "/api/csv/sample":
        response.headers.setdefault("Cache-Control", "no-store")
    return response


def _sanitize_filename(filename: str) -> str:
    """Strip directory traversal segments and control characters from uploaded filenames."""
    base = Path(filename.replace("\\", "/")).name
    cleaned = "".join(ch for ch in base if ord(ch) >= 32 and ord(ch) != 127).strip()
    return cleaned[:MAX_FILENAME_LEN] or "uploaded.csv"


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    """Return consistent JSON errors containing both FastAPI detail and ok/message."""
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return JSONResponse(
        status_code=exc.status_code,
        content={"ok": False, "message": detail, "detail": exc.detail},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Return clear, consistent 422 JSON errors for schema validation failures."""
    errors = exc.errors()
    parts = []
    for err in errors[:3]:
        loc = ".".join(str(item) for item in err.get("loc", []) if item != "body")
        msg = err.get("msg", "Invalid value")
        parts.append(f"{loc}: {msg}" if loc else msg)
    summary = "; ".join(parts) if parts else "Invalid request payload."
    return JSONResponse(
        status_code=422,
        content={"ok": False, "message": summary, "detail": summary},
    )


def _require_non_blank(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be blank.")
    return cleaned


class YardStatePayload(BaseModel):
    trucks: list[dict[str, Any]] | None = None
    docks: list[dict[str, Any]] | None = None


class AllocateRequest(YardStatePayload):
    truck_id: str = Field(..., min_length=1)
    dock_id: str = Field(..., min_length=1)

    @field_validator("truck_id", "dock_id")
    @classmethod
    def validate_ids(cls, value: str) -> str:
        return _require_non_blank(value)


class DockActionRequest(YardStatePayload):
    dock_id: str = Field(..., min_length=1)

    @field_validator("dock_id")
    @classmethod
    def validate_dock_id(cls, value: str) -> str:
        return _require_non_blank(value)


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


class CsvUploadRequest(YardStatePayload):
    csv_text: str = ""
    filename: str = "uploaded.csv"


def _resolve_state(payload: YardStatePayload | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return validated deep copies of client-supplied yard state or fall back to initial data."""
    if payload is None or (payload.trucks is None and payload.docks is None):
        return get_initial_state()

    if payload.trucks is None or payload.docks is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid yard state: both 'trucks' and 'docks' must be provided together.",
        )

    if len(payload.trucks) > MAX_STATE_TRUCKS or len(payload.docks) > MAX_STATE_DOCKS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Yard state exceeds supported limits "
                f"(max {MAX_STATE_TRUCKS} trucks, {MAX_STATE_DOCKS} docks)."
            ),
        )

    trucks = deepcopy(payload.trucks)
    docks = deepcopy(payload.docks)
    valid, err = validate_yard_state(trucks, docks)
    if not valid:
        raise HTTPException(status_code=400, detail=f"Invalid yard state: {err}")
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
    yardiq_schedule = _simulate_queue_schedule(trucks, docks, mode="yardiq")
    response: dict[str, Any] = {
        "ok": ok,
        "message": message,
        "events": events or [],
        "trucks": trucks,
        "docks": docks,
        "kpis": compute_kpis(trucks, docks, _yardiq_schedule=yardiq_schedule),
        "wait_estimates": yardiq_schedule["estimates"],
        "comparison": compare_fcfs_vs_yardiq(trucks, docks, _yardiq_schedule=yardiq_schedule),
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
    """Parse and validate CSV arrivals before updating yard state."""
    safe_filename = _sanitize_filename(payload.filename)
    has_client_state = payload.trucks is not None or payload.docks is not None
    existing_trucks, existing_docks = _resolve_state(payload) if has_client_state else get_initial_state()

    if len(payload.csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"CSV upload exceeds maximum allowed size ({MAX_CSV_BYTES // 1024} KB).",
        )

    parsed_trucks, errors = parse_trucks_csv(payload.csv_text)
    if parsed_trucks and not errors:
        target_docks = existing_docks if has_client_state else get_initial_state()[1]
        for dock in target_docks:
            if dock["status"] == "Occupied":
                dock["status"] = "Available"
                dock["assigned_truck"] = None
                dock["remaining_mins"] = 0
        return _build_response(
            parsed_trucks,
            target_docks,
            ok=True,
            message=f"Loaded {len(parsed_trucks)} truck(s) from user-uploaded CSV '{safe_filename}'.",
            events=[f"CSV loaded: {safe_filename} ({len(parsed_trucks)} trucks)."],
            data_source="USER CSV",
            source_detail=safe_filename,
        )

    err_preview = "; ".join(errors[:3]) if errors else "Empty CSV"
    if len(errors) > 3:
        err_preview = f"{err_preview} (+{len(errors) - 3} more)"
    event_errors = errors[:5]
    if len(errors) > 5:
        event_errors.append(f"...and {len(errors) - 5} more validation error(s).")

    if has_client_state:
        return _build_response(
            existing_trucks,
            existing_docks,
            ok=False,
            message=f"CSV rejected ({err_preview}). Existing yard state was not modified.",
            events=event_errors,
        )

    return _build_response(
        existing_trucks,
        existing_docks,
        ok=False,
        message=f"CSV rejected ({err_preview}). Reverted to built-in sample fallback.",
        events=event_errors,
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
    """Check trailer + cargo compatibility and availability for a selected truck and dock."""
    trucks, docks = _resolve_state(payload)
    truck = next((t for t in trucks if t["truck_id"] == payload.truck_id), None)
    if truck is None:
        return {"compatible": False, "reason": f"Truck '{payload.truck_id}' not found."}
    dock = next((d for d in docks if d["dock_id"] == payload.dock_id), None)
    if dock is None:
        return {"compatible": False, "reason": f"Dock '{payload.dock_id}' not found."}

    ok, reason = is_dock_compatible(truck, dock)
    if not ok:
        return {"compatible": False, "reason": reason}
    if truck["status"] != "Waiting":
        return {"compatible": False, "reason": f"Truck '{payload.truck_id}' is '{truck['status']}', not Waiting."}
    if dock["status"] != "Available":
        return {"compatible": False, "reason": f"Dock '{payload.dock_id}' is currently '{dock['status']}'."}
    return {"compatible": True, "reason": "Compatible"}
