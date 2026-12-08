"""Core yard state, rule-based smart allocation, wait-time estimation, and simulations."""

from __future__ import annotations

from copy import deepcopy
import csv
import io
from typing import Any

PRIORITY_RANK = {"Urgent": 0, "Standard": 1, "Low": 2}
TRAILER_TYPES = ["Dry Van", "Reefer", "Flatbed"]
CARGO_TYPES = ["General Freight", "Cold Chain", "Heavy / Steel", "Hazmat"]
OPERATIONS = ["Inbound", "Outbound"]
PRIORITIES = ["Urgent", "Standard", "Low"]
TRUCK_STATUSES = ["Waiting", "Docked", "Completed"]
DOCK_STATUSES = ["Available", "Occupied", "Maintenance", "Breakdown"]

MIN_SERVICE_MINS = 10
MAX_SERVICE_MINS = 1440
MAX_CSV_BYTES = 512 * 1024
MAX_CSV_ROWS = 1000
MAX_ID_LEN = 32
MAX_CARRIER_LEN = 80
MAX_NOTES_LEN = 300

INITIAL_DOCKS: list[dict[str, Any]] = [
    {
        "dock_id": "D-01",
        "zone": "North Bay",
        "supported_types": ["Dry Van", "Reefer"],
        "supported_cargo": ["General Freight", "Hazmat"],
        "status": "Occupied",
        "assigned_truck": "TRK-101",
        "remaining_mins": 20,
    },
    {
        "dock_id": "D-02",
        "zone": "North Bay",
        "supported_types": ["Dry Van"],
        "supported_cargo": ["General Freight"],
        "status": "Available",
        "assigned_truck": None,
        "remaining_mins": 0,
    },
    {
        "dock_id": "D-03",
        "zone": "Cold Storage",
        "supported_types": ["Reefer"],
        "supported_cargo": ["Cold Chain"],
        "status": "Occupied",
        "assigned_truck": "TRK-102",
        "remaining_mins": 30,
    },
    {
        "dock_id": "D-04",
        "zone": "Cold Storage",
        "supported_types": ["Reefer", "Dry Van"],
        "supported_cargo": ["Cold Chain", "General Freight"],
        "status": "Available",
        "assigned_truck": None,
        "remaining_mins": 0,
    },
    {
        "dock_id": "D-05",
        "zone": "South Bay",
        "supported_types": ["Flatbed", "Dry Van"],
        "supported_cargo": ["Heavy / Steel", "General Freight"],
        "status": "Maintenance",
        "assigned_truck": None,
        "remaining_mins": 0,
    },
    {
        "dock_id": "D-06",
        "zone": "South Bay",
        "supported_types": ["Dry Van", "Flatbed"],
        "supported_cargo": ["Heavy / Steel", "General Freight", "Hazmat"],
        "status": "Available",
        "assigned_truck": None,
        "remaining_mins": 0,
    },
]

INITIAL_TRUCKS: list[dict[str, Any]] = [
    {
        "truck_id": "TRK-101",
        "carrier": "Apex Freight",
        "trailer_type": "Dry Van",
        "cargo_type": "General Freight",
        "operation": "Inbound",
        "priority": "Standard",
        "eta": "08:15",
        "service_mins": 40,
        "status": "Docked",
        "assigned_dock": "D-01",
        "allocation_reason": "Pre-docked sample assignment: Dry Van + General Freight at North Bay.",
        "notes": "Palletized retail stock",
    },
    {
        "truck_id": "TRK-102",
        "carrier": "FrostLine Logistics",
        "trailer_type": "Reefer",
        "cargo_type": "Cold Chain",
        "operation": "Inbound",
        "priority": "Urgent",
        "eta": "08:25",
        "service_mins": 45,
        "status": "Docked",
        "assigned_dock": "D-03",
        "allocation_reason": "Pre-docked sample assignment: Reefer + Cold Chain at dedicated Cold Storage dock D-03.",
        "notes": "Temp-controlled -18C",
    },
    {
        "truck_id": "TRK-103",
        "carrier": "IronHaul Transport",
        "trailer_type": "Flatbed",
        "cargo_type": "Heavy / Steel",
        "operation": "Outbound",
        "priority": "Urgent",
        "eta": "08:40",
        "service_mins": 50,
        "status": "Waiting",
        "assigned_dock": None,
        "notes": "Steel coils - crane bay",
    },
    {
        "truck_id": "TRK-104",
        "carrier": "Metro Cargo",
        "trailer_type": "Dry Van",
        "cargo_type": "General Freight",
        "operation": "Inbound",
        "priority": "Standard",
        "eta": "08:55",
        "service_mins": 35,
        "status": "Waiting",
        "assigned_dock": None,
        "notes": "General hardware",
    },
    {
        "truck_id": "TRK-105",
        "carrier": "Polar Express Freight",
        "trailer_type": "Reefer",
        "cargo_type": "Cold Chain",
        "operation": "Inbound",
        "priority": "Urgent",
        "eta": "09:10",
        "service_mins": 40,
        "status": "Waiting",
        "assigned_dock": None,
        "notes": "Perishable produce",
    },
    {
        "truck_id": "TRK-106",
        "carrier": "Summit Carriers",
        "trailer_type": "Dry Van",
        "cargo_type": "General Freight",
        "operation": "Outbound",
        "priority": "Low",
        "eta": "08:30",
        "service_mins": 30,
        "status": "Waiting",
        "assigned_dock": None,
        "notes": "Empty return load",
    },
    {
        "truck_id": "TRK-107",
        "carrier": "Valley Trucking",
        "trailer_type": "Dry Van",
        "cargo_type": "General Freight",
        "operation": "Inbound",
        "priority": "Standard",
        "eta": "07:45",
        "service_mins": 35,
        "status": "Completed",
        "assigned_dock": None,
        "notes": "Unloaded and cleared",
    },
]

SAMPLE_CSV_TEMPLATE = (
    "truck_id,carrier,trailer_type,cargo_type,operation,priority,eta,service_mins,notes\n"
    "TRK-201,Apex Freight,Dry Van,General Freight,Inbound,Standard,08:10,35,Retail cartons\n"
    "TRK-202,Polar Express,Reefer,Cold Chain,Inbound,Urgent,08:35,45,Frozen dairy\n"
    "TRK-203,IronHaul,Flatbed,Heavy / Steel,Outbound,Urgent,08:45,50,Structural beams\n"
    "TRK-204,ChemSafe Logistics,Dry Van,Hazmat,Inbound,Urgent,09:00,40,Class 3 drums\n"
    "TRK-205,Summit Carriers,Dry Van,General Freight,Outbound,Low,08:20,30,Return pallets\n"
)


def get_initial_state() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return deep copies of the initial sample trucks and docks."""
    return deepcopy(INITIAL_TRUCKS), deepcopy(INITIAL_DOCKS)


def _find_by_id(items: list[dict[str, Any]], key: str, value: str) -> dict[str, Any] | None:
    target = value.strip()
    for item in items:
        if item.get(key) == target:
            return item
    return None


def normalize_eta(eta: Any) -> str | None:
    """Parse and normalize an HH:MM 24-hour time string, or return None if invalid."""
    if not isinstance(eta, str):
        return None
    parts = eta.strip().split(":")
    if len(parts) != 2:
        return None
    hour_str, min_str = parts
    if not (1 <= len(hour_str) <= 2 and len(min_str) == 2):
        return None
    if not (hour_str.isascii() and hour_str.isdigit() and min_str.isascii() and min_str.isdigit()):
        return None
    hours, mins = int(hour_str), int(min_str)
    if not (0 <= hours <= 23 and 0 <= mins <= 59):
        return None
    return f"{hours:02d}:{mins:02d}"


def is_valid_eta(eta: Any) -> bool:
    """Validate HH:MM 24-hour time string."""
    return normalize_eta(eta) is not None


def _eta_to_minutes(eta: Any) -> int:
    """Convert valid HH:MM string to minutes since midnight; invalid values sort last."""
    normalized = normalize_eta(eta)
    if normalized is None:
        return 9999
    hours, mins = normalized.split(":")
    return int(hours) * 60 + int(mins)


def _parse_service_mins(raw: Any, *, default: int | None = None) -> tuple[int | None, str | None]:
    """Validate service_mins as an integer within [MIN_SERVICE_MINS, MAX_SERVICE_MINS]."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if default is not None:
            return default, None
        return None, f"service_mins must be an integer between {MIN_SERVICE_MINS} and {MAX_SERVICE_MINS}."
    if isinstance(raw, bool):
        return None, f"Invalid service_mins '{raw}'."
    if isinstance(raw, int):
        value = raw
    elif isinstance(raw, float) and raw.is_integer():
        value = int(raw)
    elif isinstance(raw, str):
        try:
            value = int(raw.strip())
        except ValueError:
            return None, f"Invalid service_mins '{raw}'."
    else:
        return None, f"Invalid service_mins '{raw}'."

    if not (MIN_SERVICE_MINS <= value <= MAX_SERVICE_MINS):
        return (
            None,
            f"service_mins must be between {MIN_SERVICE_MINS} and {MAX_SERVICE_MINS} minutes (got {value}).",
        )
    return value, None


def _has_control_chars(value: str, *, allow_whitespace: bool = False) -> bool:
    for ch in value:
        code = ord(ch)
        if code < 32 or code == 127:
            if allow_whitespace and ch in ("\t", "\n", "\r"):
                continue
            return True
    return False


def _validate_and_build_truck(
    *,
    truck_id: Any,
    carrier: Any,
    trailer_type: Any,
    cargo_type: Any,
    operation: Any,
    priority: Any,
    eta: Any,
    service_mins: Any = 40,
    notes: Any = "",
) -> tuple[dict[str, Any] | None, str | None]:
    """Validate and normalize a new Waiting truck record shared by intake and CSV parsing."""
    if not isinstance(truck_id, str) or not truck_id.strip():
        return None, "Truck ID is required."
    if not isinstance(carrier, str) or not carrier.strip():
        return None, "Carrier name is required."

    clean_id = truck_id.strip().upper()
    clean_carrier = carrier.strip()
    if len(clean_id) > MAX_ID_LEN or _has_control_chars(clean_id):
        return None, f"Truck ID must be at most {MAX_ID_LEN} characters with no control characters."
    if len(clean_carrier) > MAX_CARRIER_LEN or _has_control_chars(clean_carrier):
        return None, f"Carrier name must be at most {MAX_CARRIER_LEN} characters with no control characters."

    norm_eta = normalize_eta(eta)
    if norm_eta is None:
        return None, "Valid ETA (HH:MM, 00:00-23:59) is required."

    clean_trailer = trailer_type.strip() if isinstance(trailer_type, str) else ""
    clean_cargo = cargo_type.strip() if isinstance(cargo_type, str) else ""
    clean_op = operation.strip() if isinstance(operation, str) else ""
    clean_priority = priority.strip() if isinstance(priority, str) else ""

    if clean_trailer not in TRAILER_TYPES:
        return None, f"Invalid trailer type '{trailer_type}'."
    if clean_cargo not in CARGO_TYPES:
        return None, f"Invalid cargo type '{cargo_type}'."
    if clean_op not in OPERATIONS:
        return None, f"Invalid operation '{operation}'."
    if clean_priority not in PRIORITIES:
        return None, f"Invalid priority '{priority}'."

    parsed_svc, svc_err = _parse_service_mins(service_mins)
    if svc_err is not None or parsed_svc is None:
        return None, svc_err

    clean_notes = notes.strip() if isinstance(notes, str) else ""
    if len(clean_notes) > MAX_NOTES_LEN or _has_control_chars(clean_notes, allow_whitespace=True):
        return None, f"Notes must be at most {MAX_NOTES_LEN} characters with no control characters."
    return (
        {
            "truck_id": clean_id,
            "carrier": clean_carrier,
            "trailer_type": clean_trailer,
            "cargo_type": clean_cargo,
            "operation": clean_op,
            "priority": clean_priority,
            "eta": norm_eta,
            "service_mins": parsed_svc,
            "status": "Waiting",
            "assigned_dock": None,
            "notes": clean_notes,
        },
        None,
    )


def _validate_dock_entry(dock: Any, index: int, seen_docks: set[str]) -> str | None:
    """Validate schema and local invariants for a single dock dictionary."""
    if not isinstance(dock, dict):
        return f"Dock at index {index} must be an object."
    dock_id = dock.get("dock_id")
    if (
        not isinstance(dock_id, str)
        or not dock_id.strip()
        or len(dock_id.strip()) > MAX_ID_LEN
        or _has_control_chars(dock_id)
    ):
        return f"Dock at index {index} is missing a valid dock_id."
    clean_dock_id = dock_id.strip()
    if clean_dock_id in seen_docks:
        return f"Duplicate dock_id '{clean_dock_id}'."
    seen_docks.add(clean_dock_id)

    zone = dock.get("zone")
    if not isinstance(zone, str) or not zone.strip():
        return f"Dock '{clean_dock_id}' is missing a valid zone."

    status = dock.get("status")
    if status not in DOCK_STATUSES:
        return f"Dock '{clean_dock_id}' has invalid status '{status}'."

    supported_types = dock.get("supported_types")
    if (
        not isinstance(supported_types, list)
        or not supported_types
        or any(t not in TRAILER_TYPES for t in supported_types)
    ):
        return f"Dock '{clean_dock_id}' must define valid supported_types."

    supported_cargo = dock.get("supported_cargo")
    if (
        not isinstance(supported_cargo, list)
        or not supported_cargo
        or any(c not in CARGO_TYPES for c in supported_cargo)
    ):
        return f"Dock '{clean_dock_id}' must define valid supported_cargo."

    rem = dock.get("remaining_mins", 0)
    if isinstance(rem, bool) or not isinstance(rem, int) or rem < 0:
        return f"Dock '{clean_dock_id}' has invalid remaining_mins '{rem}'."

    assigned_truck = dock.get("assigned_truck")
    if assigned_truck is not None and (not isinstance(assigned_truck, str) or not assigned_truck.strip()):
        return f"Dock '{clean_dock_id}' has invalid assigned_truck."

    if status == "Occupied" and not assigned_truck:
        return f"Occupied dock '{clean_dock_id}' must have an assigned_truck."
    if status != "Occupied" and assigned_truck is not None:
        return f"Non-occupied dock '{clean_dock_id}' ({status}) cannot have assigned_truck '{assigned_truck}'."
    if status != "Occupied" and rem != 0:
        return f"Non-occupied dock '{clean_dock_id}' ({status}) must have remaining_mins = 0."
    return None


def _validate_truck_entry(truck: Any, index: int, seen_trucks: set[str]) -> str | None:
    """Validate schema and local invariants for a single truck dictionary."""
    if not isinstance(truck, dict):
        return f"Truck at index {index} must be an object."
    truck_id = truck.get("truck_id")
    if (
        not isinstance(truck_id, str)
        or not truck_id.strip()
        or len(truck_id.strip()) > MAX_ID_LEN
        or _has_control_chars(truck_id)
    ):
        return f"Truck at index {index} is missing a valid truck_id."
    norm_id = truck_id.strip().upper()
    if norm_id in seen_trucks:
        return f"Duplicate truck_id '{truck_id.strip()}'."
    seen_trucks.add(norm_id)

    carrier = truck.get("carrier")
    if (
        not isinstance(carrier, str)
        or not carrier.strip()
        or len(carrier.strip()) > MAX_CARRIER_LEN
        or _has_control_chars(carrier)
    ):
        return f"Truck '{truck_id}' is missing a valid carrier."
    if truck.get("trailer_type") not in TRAILER_TYPES:
        return f"Truck '{truck_id}' has invalid trailer_type '{truck.get('trailer_type')}'."
    if truck.get("cargo_type") not in CARGO_TYPES:
        return f"Truck '{truck_id}' has invalid cargo_type '{truck.get('cargo_type')}'."
    if truck.get("operation") not in OPERATIONS:
        return f"Truck '{truck_id}' has invalid operation '{truck.get('operation')}'."
    if truck.get("priority") not in PRIORITIES:
        return f"Truck '{truck_id}' has invalid priority '{truck.get('priority')}'."
    if not is_valid_eta(truck.get("eta")):
        return f"Truck '{truck_id}' has invalid eta '{truck.get('eta')}'."
    if truck.get("status") not in TRUCK_STATUSES:
        return f"Truck '{truck_id}' has invalid status '{truck.get('status')}'."

    if "service_mins" in truck:
        _, svc_err = _parse_service_mins(truck.get("service_mins"))
        if svc_err is not None:
            return f"Truck '{truck_id}': {svc_err}"

    notes = truck.get("notes")
    if notes is not None and not isinstance(notes, str):
        return f"Truck '{truck_id}' notes must be a string."

    assigned_dock = truck.get("assigned_dock")
    if assigned_dock is not None and (not isinstance(assigned_dock, str) or not assigned_dock.strip()):
        return f"Truck '{truck_id}' has invalid assigned_dock."

    status = truck.get("status")
    if status == "Docked" and not assigned_dock:
        return f"Docked truck '{truck_id}' must have an assigned_dock."
    if status != "Docked" and assigned_dock is not None:
        return f"Truck '{truck_id}' with status '{status}' cannot have assigned_dock '{assigned_dock}'."
    return None


def validate_yard_state(trucks: Any, docks: Any) -> tuple[bool, str]:
    """Validate structure, domain enums, uniqueness, and truck-dock referential integrity."""
    if not isinstance(trucks, list) or not isinstance(docks, list) or len(docks) == 0:
        return False, "docks must be a non-empty list and trucks must be a list."

    seen_docks: set[str] = set()
    docks_by_id: dict[str, dict[str, Any]] = {}
    for idx, dock in enumerate(docks):
        err = _validate_dock_entry(dock, idx, seen_docks)
        if err is not None:
            return False, err
        docks_by_id[dock["dock_id"].strip()] = dock

    seen_trucks: set[str] = set()
    trucks_by_id: dict[str, dict[str, Any]] = {}
    for idx, truck in enumerate(trucks):
        err = _validate_truck_entry(truck, idx, seen_trucks)
        if err is not None:
            return False, err
        trucks_by_id[truck["truck_id"].strip()] = truck

    dock_claimants: dict[str, str] = {}
    truck_claimants: dict[str, str] = {}

    for dock in docks:
        if dock["status"] != "Occupied":
            continue
        dock_id = dock["dock_id"].strip()
        tid = dock["assigned_truck"].strip()
        if tid in truck_claimants:
            return False, f"Truck '{tid}' is assigned to multiple docks ({truck_claimants[tid]}, {dock_id})."
        truck_claimants[tid] = dock_id

        truck = trucks_by_id.get(tid)
        if truck is None:
            return False, f"Dock '{dock_id}' references unknown truck '{tid}'."
        if truck["status"] != "Docked" or (truck.get("assigned_dock") or "").strip() != dock_id:
            return False, f"Dock '{dock_id}' and truck '{tid}' assignment state do not match."

    for truck in trucks:
        if truck["status"] != "Docked":
            continue
        tid = truck["truck_id"].strip()
        did = truck["assigned_dock"].strip()
        if did in dock_claimants:
            return False, f"Dock '{did}' has multiple docked trucks ({dock_claimants[did]}, {tid})."
        dock_claimants[did] = tid

        dock = docks_by_id.get(did)
        if dock is None:
            return False, f"Truck '{tid}' references unknown dock '{did}'."
        if dock["status"] != "Occupied" or (dock.get("assigned_truck") or "").strip() != tid:
            return False, f"Truck '{tid}' and dock '{did}' assignment state do not match."

    return True, "Valid yard state."


def is_dock_compatible(truck: dict[str, Any], dock: dict[str, Any]) -> tuple[bool, str]:
    """Check both trailer type and cargo compatibility for a truck-dock pair."""
    trailer_ok = truck["trailer_type"] in dock["supported_types"]
    cargo_ok = truck["cargo_type"] in dock["supported_cargo"]

    if not trailer_ok and not cargo_ok:
        supported_t = ", ".join(dock["supported_types"])
        supported_c = ", ".join(dock["supported_cargo"])
        return (
            False,
            f"Incompatible trailer and cargo: {truck['truck_id']} "
            f"({truck['trailer_type']} / {truck['cargo_type']}) cannot use {dock['dock_id']} "
            f"(supports trailers: {supported_t}; cargo: {supported_c}).",
        )
    if not trailer_ok:
        supported = ", ".join(dock["supported_types"])
        return (
            False,
            f"Incompatible trailer: {truck['truck_id']} ({truck['trailer_type']}) "
            f"cannot use {dock['dock_id']} (supports: {supported}).",
        )
    if not cargo_ok:
        supported_cargo = ", ".join(dock["supported_cargo"])
        return (
            False,
            f"Incompatible cargo: {truck['truck_id']} ({truck['cargo_type']}) "
            f"cannot use {dock['dock_id']} (cargo: {supported_cargo}).",
        )
    return True, "Compatible"


def _dock_fit_score(dock: dict[str, Any]) -> tuple[int, str]:
    """Prefer more specialized docks (fewer supported combinations) to keep versatile docks free."""
    breadth = len(dock["supported_types"]) + len(dock["supported_cargo"])
    return (breadth, dock["dock_id"])


def _compatible_available_docks(truck: dict[str, Any], docks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return all currently Available docks compatible with the given truck."""
    return [d for d in docks if d["status"] == "Available" and is_dock_compatible(truck, d)[0]]


def explain_dock_selection(
    truck: dict[str, Any],
    chosen_dock: dict[str, Any],
    candidate_docks: list[dict[str, Any]],
) -> str:
    """Return a concise rule-based explanation for why chosen_dock was selected."""
    fit_breadth = len(chosen_dock["supported_types"]) + len(chosen_dock["supported_cargo"])
    if len(candidate_docks) <= 1:
        fit_note = "only compatible operational dock"
    elif fit_breadth <= 2:
        fit_note = f"tightest specialized fit (score {fit_breadth}) to preserve multi-purpose docks"
    else:
        fit_note = f"best available compatibility fit (score {fit_breadth} across {len(candidate_docks)} candidates)"
    return (
        f"Matched {truck['trailer_type']} + {truck['cargo_type']} "
        f"({truck['priority']} priority); {fit_note}."
    )


def recommend_dock_for_truck(
    truck: dict[str, Any],
    docks: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str]:
    """Recommend the best available dock for a truck with a clear explanation."""
    available = [d for d in docks if d["status"] == "Available"]
    if not available:
        occupied = sum(1 for d in docks if d["status"] == "Occupied")
        offline = sum(1 for d in docks if d["status"] in ("Maintenance", "Breakdown"))
        compat_busy = [
            f"{d['dock_id']} ({d['status']})" for d in docks if is_dock_compatible(truck, d)[0]
        ]
        detail = f" ({occupied} occupied, {offline} offline)"
        hint = f" Compatible dock(s): {', '.join(compat_busy)}." if compat_busy else ""
        return None, f"All docks are currently occupied or offline{detail}.{hint}"

    compatible = [d for d in available if is_dock_compatible(truck, d)[0]]
    if not compatible:
        compat_other = [
            f"{d['dock_id']} ({d['status']})"
            for d in docks
            if d["status"] != "Available" and is_dock_compatible(truck, d)[0]
        ]
        hint = (
            f" Compatible dock(s) currently unavailable: {', '.join(compat_other)}."
            if compat_other
            else " No dock in this yard supports that trailer/cargo combination."
        )
        return (
            None,
            f"No available dock supports {truck['trailer_type']} + {truck['cargo_type']}.{hint}",
        )

    best = min(compatible, key=_dock_fit_score)
    return best, explain_dock_selection(truck, best, compatible)


def assign_truck_to_dock(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
    truck_id: str,
    dock_id: str,
    reason: str | None = None,
) -> tuple[bool, str]:
    """Assign a waiting truck to a compatible available dock with duplicate/conflict guards."""
    clean_tid = truck_id.strip() if isinstance(truck_id, str) else ""
    clean_did = dock_id.strip() if isinstance(dock_id, str) else ""
    if not clean_tid or not clean_did:
        return False, "Both truck_id and dock_id are required."

    truck = _find_by_id(trucks, "truck_id", clean_tid)
    if truck is None:
        return False, f"Truck '{clean_tid}' not found."
    if truck["status"] != "Waiting":
        return False, f"Truck '{clean_tid}' is '{truck['status']}', not Waiting."
    if truck.get("assigned_dock") is not None:
        return False, f"Truck '{clean_tid}' already has assigned dock '{truck['assigned_dock']}'."

    existing_dock_for_truck = next(
        (d["dock_id"] for d in docks if d.get("assigned_truck") == clean_tid), None
    )
    if existing_dock_for_truck is not None:
        return False, f"Truck '{clean_tid}' is already assigned to dock '{existing_dock_for_truck}'."

    dock = _find_by_id(docks, "dock_id", clean_did)
    if dock is None:
        return False, f"Dock '{clean_did}' not found."
    if dock["status"] != "Available":
        return False, f"Dock '{clean_did}' is currently '{dock['status']}'."
    if dock.get("assigned_truck") is not None:
        return False, f"Dock '{clean_did}' already holds assigned truck '{dock['assigned_truck']}'."

    existing_truck_at_dock = next(
        (
            t["truck_id"]
            for t in trucks
            if t.get("assigned_dock") == clean_did and t.get("status") == "Docked"
        ),
        None,
    )
    if existing_truck_at_dock is not None:
        return False, f"Dock '{clean_did}' is already occupied by '{existing_truck_at_dock}'."

    compatible, compat_reason = is_dock_compatible(truck, dock)
    if not compatible:
        return False, compat_reason

    svc_mins, svc_err = _parse_service_mins(truck.get("service_mins", 40), default=40)
    if svc_err is not None or svc_mins is None:
        return False, svc_err

    available_compat = _compatible_available_docks(truck, docks)
    selection_reason = reason or explain_dock_selection(truck, dock, available_compat)

    truck["status"] = "Docked"
    truck["assigned_dock"] = clean_did
    truck["allocation_reason"] = selection_reason
    dock["status"] = "Occupied"
    dock["assigned_truck"] = clean_tid
    dock["remaining_mins"] = svc_mins
    return (
        True,
        f"Assigned {clean_tid} ({truck['priority']} | {truck['cargo_type']}) to {clean_did} ({dock['zone']}). Reason: {selection_reason}",
    )


def _rank_waiting_yardiq(trucks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order waiting trucks by priority (Urgent > Standard > Low), then ETA ascending, then truck ID."""
    waiting = [t for t in trucks if t.get("status") == "Waiting"]
    return sorted(
        waiting,
        key=lambda t: (
            PRIORITY_RANK.get(t.get("priority"), 99),
            _eta_to_minutes(t.get("eta")),
            t.get("truck_id", ""),
        ),
    )


def _find_best_dock(truck: dict[str, Any], docks: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the tightest compatible available dock for a truck."""
    candidates = _compatible_available_docks(truck, docks)
    if not candidates:
        return None
    return min(candidates, key=_dock_fit_score)


def auto_assign_next_truck(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
) -> tuple[bool, str]:
    """Assign the highest-priority waiting truck to the best-fit compatible available dock."""
    waiting_sorted = _rank_waiting_yardiq(trucks)
    if not waiting_sorted:
        return False, "No waiting trucks in the queue."
    if not any(d["status"] == "Available" for d in docks):
        return False, "No available docks right now."

    for truck in waiting_sorted:
        best_dock = _find_best_dock(truck, docks)
        if best_dock is not None:
            return assign_truck_to_dock(trucks, docks, truck["truck_id"], best_dock["dock_id"])

    return False, "No compatible available dock matches any waiting truck."


def smart_allocate_all(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
) -> tuple[bool, str, list[str]]:
    """Greedily allocate as many waiting trucks as possible using YARDIQ priority + cargo rules."""
    waiting_sorted = _rank_waiting_yardiq(trucks)
    if not waiting_sorted:
        return False, "No waiting trucks in the queue.", []
    if not any(d["status"] == "Available" for d in docks):
        return False, "No available docks right now.", []

    events: list[str] = []
    for truck in waiting_sorted:
        best_dock = _find_best_dock(truck, docks)
        if best_dock is None:
            continue
        ok, msg = assign_truck_to_dock(trucks, docks, truck["truck_id"], best_dock["dock_id"])
        if ok:
            events.append(msg)

    if not events:
        return False, "No waiting trucks could be matched to currently available docks.", events
    return True, f"Smart-allocated {len(events)} truck(s) by priority and cargo fit.", events


def release_dock(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
    dock_id: str,
    mark_completed: bool = True,
) -> tuple[bool, str]:
    """Release an occupied dock, marking its docked truck as Completed or returning it to Waiting."""
    clean_did = dock_id.strip() if isinstance(dock_id, str) else ""
    if not clean_did:
        return False, "dock_id is required."

    dock = _find_by_id(docks, "dock_id", clean_did)
    if dock is None:
        return False, f"Dock '{clean_did}' not found."
    if dock["status"] != "Occupied" or not dock.get("assigned_truck"):
        return False, f"Dock '{clean_did}' is not currently occupied."

    truck_id = dock["assigned_truck"]
    truck = _find_by_id(trucks, "truck_id", truck_id)
    if truck is None:
        return False, f"Cannot release {clean_did}: assigned truck '{truck_id}' not found in yard state."
    if truck.get("status") != "Docked" or truck.get("assigned_dock") != clean_did:
        return (
            False,
            f"Cannot release {clean_did}: truck '{truck_id}' is not docked at '{clean_did}'.",
        )

    truck["assigned_dock"] = None
    truck["status"] = "Completed" if mark_completed else "Waiting"
    if not mark_completed:
        truck["allocation_reason"] = f"Returned to queue from {clean_did}."

    dock["status"] = "Available"
    dock["assigned_truck"] = None
    dock["remaining_mins"] = 0
    outcome = "completed" if mark_completed else "returned to Waiting queue"
    return True, f"Released {clean_did}; {truck_id} {outcome}."


def set_dock_maintenance(
    docks: list[dict[str, Any]],
    dock_id: str,
    maintenance: bool,
) -> tuple[bool, str]:
    """Transition a dock strictly between Available and Maintenance."""
    clean_did = dock_id.strip() if isinstance(dock_id, str) else ""
    if not clean_did:
        return False, "dock_id is required."

    dock = _find_by_id(docks, "dock_id", clean_did)
    if dock is None:
        return False, f"Dock '{clean_did}' not found."
    if dock["status"] == "Occupied" or dock.get("assigned_truck") is not None:
        return False, f"Release {clean_did} before changing maintenance status."

    if maintenance:
        if dock["status"] == "Maintenance":
            return False, f"{clean_did} is already in Maintenance."
        if dock["status"] == "Breakdown":
            return False, f"{clean_did} is in Breakdown state; restore it before placing into Maintenance."
        dock["status"] = "Maintenance"
        dock["remaining_mins"] = 0
        return True, f"{clean_did} placed into Maintenance."

    if dock["status"] == "Available":
        return False, f"{clean_did} is already Available."
    if dock["status"] == "Breakdown":
        return False, f"{clean_did} is in Breakdown state; use restore to recover it."
    dock["status"] = "Available"
    dock["remaining_mins"] = 0
    return True, f"{clean_did} restored to Available."


def restore_dock(docks: list[dict[str, Any]], dock_id: str) -> tuple[bool, str]:
    """Restore a Breakdown or Maintenance dock back to Available."""
    clean_did = dock_id.strip() if isinstance(dock_id, str) else ""
    if not clean_did:
        return False, "dock_id is required."

    dock = _find_by_id(docks, "dock_id", clean_did)
    if dock is None:
        return False, f"Dock '{clean_did}' not found."
    if dock["status"] == "Occupied" or dock.get("assigned_truck") is not None:
        return False, f"Release {clean_did} before restoring."
    if dock["status"] == "Available":
        return False, f"{clean_did} is already Available."
    if dock["status"] not in ("Maintenance", "Breakdown"):
        return False, f"Dock '{clean_did}' cannot be restored from '{dock['status']}'."

    dock["status"] = "Available"
    dock["assigned_truck"] = None
    dock["remaining_mins"] = 0
    return True, f"{clean_did} restored to Available."


def simulate_dock_breakdown(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
    dock_id: str,
) -> tuple[bool, str, list[str]]:
    """Simulate dock breakdown, safely displace any assigned truck, and reschedule by priority."""
    clean_did = dock_id.strip() if isinstance(dock_id, str) else ""
    if not clean_did:
        return False, "dock_id is required.", []

    dock = _find_by_id(docks, "dock_id", clean_did)
    if dock is None:
        return False, f"Dock '{clean_did}' not found.", []
    if dock["status"] == "Breakdown":
        return False, f"{clean_did} is already in Breakdown state.", []

    displaced_id = dock.get("assigned_truck")
    displaced_truck: dict[str, Any] | None = None
    if dock["status"] == "Occupied":
        if not displaced_id:
            return False, f"Occupied dock '{clean_did}' has no assigned truck.", []
        displaced_truck = _find_by_id(trucks, "truck_id", displaced_id)
        if (
            displaced_truck is None
            or displaced_truck.get("status") != "Docked"
            or displaced_truck.get("assigned_dock") != clean_did
        ):
            return (
                False,
                f"Cannot trigger breakdown on {clean_did}: assigned truck '{displaced_id}' is inconsistent.",
                [],
            )
    elif displaced_id is not None:
        return (
            False,
            f"Non-occupied dock '{clean_did}' unexpectedly references truck '{displaced_id}'.",
            [],
        )

    events: list[str] = []
    if displaced_truck is not None and displaced_id is not None:
        displaced_truck["status"] = "Waiting"
        displaced_truck["assigned_dock"] = None
        displaced_truck["allocation_reason"] = (
            f"Displaced by {clean_did} breakdown; awaiting rescheduling."
        )
        existing_notes = displaced_truck.get("notes") or ""
        note_tag = f"[Rescheduled from {clean_did} breakdown]"
        if note_tag not in existing_notes:
            displaced_truck["notes"] = f"{existing_notes} {note_tag}".strip()
        events.append(f"Breakdown at {clean_did}: displaced {displaced_id} back to Waiting queue.")
    else:
        events.append(f"Breakdown triggered at {clean_did} ({dock['zone']}).")

    dock["status"] = "Breakdown"
    dock["assigned_truck"] = None
    dock["remaining_mins"] = 0

    # Allocate waiting trucks strictly in priority + ETA order so Urgent trucks are never preempted.
    for truck in _rank_waiting_yardiq(trucks):
        best_dock = _find_best_dock(truck, docks)
        if best_dock is None:
            continue
        ok, assign_msg = assign_truck_to_dock(trucks, docks, truck["truck_id"], best_dock["dock_id"])
        if ok:
            if displaced_id is not None and truck["truck_id"] == displaced_id:
                events.append(f"Auto-rescheduled: {assign_msg}")
            else:
                events.append(assign_msg)

    if displaced_truck is not None and displaced_truck["status"] == "Waiting":
        events.append(
            f"No compatible available dock for {displaced_id}; remains Waiting in priority queue."
        )

    summary = f"Simulated breakdown on {clean_did}; {len(events)} rescheduling event(s) logged."
    return True, summary, events


def add_truck_arrival(
    trucks: list[dict[str, Any]],
    truck_id: str,
    carrier: str,
    trailer_type: str,
    operation: str,
    priority: str,
    eta: str,
    cargo_type: str = "General Freight",
    service_mins: int = 40,
    notes: str = "",
) -> tuple[bool, str]:
    """Validate and append a new truck arrival to the yard queue."""
    new_truck, err = _validate_and_build_truck(
        truck_id=truck_id,
        carrier=carrier,
        trailer_type=trailer_type,
        cargo_type=cargo_type,
        operation=operation,
        priority=priority,
        eta=eta,
        service_mins=service_mins,
        notes=notes,
    )
    if err is not None or new_truck is None:
        return False, err or "Invalid truck data."

    if any(t["truck_id"].upper() == new_truck["truck_id"] for t in trucks):
        return False, f"Truck ID '{new_truck['truck_id']}' already exists."

    trucks.append(new_truck)
    return (
        True,
        f"Logged arrival {new_truck['truck_id']} ({new_truck['carrier']}, {new_truck['cargo_type']}) into Waiting queue.",
    )


def _simulate_queue_schedule(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
    mode: str,
) -> dict[str, Any]:
    """Simulate waiting queue execution under 'yardiq' or 'fcfs' dispatch rules."""
    if mode not in ("yardiq", "fcfs"):
        raise ValueError(f"Unsupported simulation mode '{mode}'. Expected 'yardiq' or 'fcfs'.")

    operational_docks = [d for d in docks if d["status"] in ("Available", "Occupied")]
    dock_free_at: dict[str, int] = {
        d["dock_id"]: (int(d.get("remaining_mins", 25)) if d["status"] == "Occupied" else 0)
        for d in operational_docks
    }

    waiting = [t for t in trucks if t["status"] == "Waiting"]
    if mode == "fcfs":
        ordered = sorted(
            waiting,
            key=lambda t: (_eta_to_minutes(t["eta"]), t["truck_id"]),
        )
    else:
        ordered = _rank_waiting_yardiq(waiting)

    estimates: dict[str, dict[str, Any]] = {}
    wait_values: list[int] = []
    urgent_waits: list[int] = []
    turnaround_values: list[int] = []
    unassignable = 0

    for truck in ordered:
        compat_docks = [d for d in operational_docks if is_dock_compatible(truck, d)[0]]
        if not compat_docks:
            offline_compat = [
                f"{d['dock_id']} ({d['status']})"
                for d in docks
                if d["status"] in ("Maintenance", "Breakdown") and is_dock_compatible(truck, d)[0]
            ]
            hint = (
                f" Compatible offline dock(s): {', '.join(offline_compat)}."
                if offline_compat
                else ""
            )
            estimates[truck["truck_id"]] = {
                "est_wait_mins": None,
                "projected_dock": "No compatible dock",
                "reason": f"No operational dock supports {truck['trailer_type']} + {truck['cargo_type']}.{hint}",
            }
            unassignable += 1
            continue

        if mode == "fcfs":
            chosen = min(compat_docks, key=lambda d: (dock_free_at[d["dock_id"]], d["dock_id"]))
            reason = f"FCFS: earliest compatible dock by ETA ({truck['eta']})."
        else:
            chosen = min(
                compat_docks,
                key=lambda d: (dock_free_at[d["dock_id"]], *_dock_fit_score(d)),
            )
            earliest_time = dock_free_at[chosen["dock_id"]]
            tied_docks = [d for d in compat_docks if dock_free_at[d["dock_id"]] == earliest_time]
            base_reason = explain_dock_selection(truck, chosen, tied_docks)
            reason = (
                f"Queued behind active service (~{earliest_time} min wait); {base_reason}"
                if earliest_time > 0
                else base_reason
            )

        wait_mins = dock_free_at[chosen["dock_id"]]
        svc = int(truck.get("service_mins", 40))
        dock_free_at[chosen["dock_id"]] = wait_mins + svc

        estimates[truck["truck_id"]] = {
            "est_wait_mins": wait_mins,
            "projected_dock": chosen["dock_id"],
            "reason": reason,
        }
        wait_values.append(wait_mins)
        turnaround_values.append(wait_mins + svc)
        if truck["priority"] == "Urgent":
            urgent_waits.append(wait_mins)

    avg_wait = round(sum(wait_values) / len(wait_values), 1) if wait_values else 0.0
    urgent_avg = round(sum(urgent_waits) / len(urgent_waits), 1) if urgent_waits else 0.0
    max_wait = max(wait_values) if wait_values else 0
    avg_turnaround = (
        round(sum(turnaround_values) / len(turnaround_values), 1) if turnaround_values else 0.0
    )

    return {
        "mode": mode,
        "estimates": estimates,
        "scheduled_count": len(wait_values),
        "unassignable_count": unassignable,
        "avg_wait_mins": avg_wait,
        "urgent_avg_wait_mins": urgent_avg,
        "max_wait_mins": max_wait,
        "avg_turnaround_mins": avg_turnaround,
    }


def estimate_wait_times(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Return estimated wait minutes and projected dock per waiting truck under YARDIQ rules."""
    return _simulate_queue_schedule(trucks, docks, mode="yardiq")["estimates"]


def compare_fcfs_vs_yardiq(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
    *,
    _yardiq_schedule: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare FCFS (by ETA) vs YARDIQ (priority + cargo/trailer fit) on the current queue."""
    fcfs = _simulate_queue_schedule(trucks, docks, mode="fcfs")
    yardiq = (
        _yardiq_schedule
        if _yardiq_schedule is not None
        else _simulate_queue_schedule(trucks, docks, mode="yardiq")
    )
    return {
        "fcfs": fcfs,
        "yardiq": yardiq,
        "urgent_wait_saved_mins": round(
            fcfs["urgent_avg_wait_mins"] - yardiq["urgent_avg_wait_mins"], 1
        ),
        "avg_wait_delta_mins": round(fcfs["avg_wait_mins"] - yardiq["avg_wait_mins"], 1),
    }


def parse_trucks_csv(csv_text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse and validate truck arrivals from CSV text, returning (trucks, errors)."""
    if not isinstance(csv_text, str):
        return [], ["Uploaded CSV payload must be text."]
    if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        return [], [f"Uploaded CSV exceeds the {MAX_CSV_BYTES // 1024} KB size limit."]

    cleaned_text = csv_text.lstrip("\ufeff").strip()
    if not cleaned_text:
        return [], ["Uploaded CSV is empty or missing a header row."]

    reader = csv.DictReader(io.StringIO(cleaned_text))
    if not reader.fieldnames:
        return [], ["Uploaded CSV is empty or missing a header row."]

    required = {"truck_id", "carrier", "trailer_type", "operation", "priority", "eta"}
    normalized_fields = {f.strip().lower() for f in reader.fieldnames if f}
    missing = sorted(required - normalized_fields)
    if missing:
        return [], [f"Missing required CSV column(s): {', '.join(missing)}"]

    trucks: list[dict[str, Any]] = []
    errors: list[str] = []
    seen_ids: set[str] = set()

    for idx, raw_row in enumerate(reader, start=2):
        if idx - 1 > MAX_CSV_ROWS:
            errors.append(f"CSV exceeds maximum allowed {MAX_CSV_ROWS} truck rows.")
            break
        if None in raw_row:
            errors.append(f"Row {idx}: unexpected extra column(s) beyond header.")
            continue

        row = {k.strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
        truck_id = row.get("truck_id", "")
        carrier = row.get("carrier", "")
        eta = row.get("eta", "")
        if not truck_id or not carrier or not eta:
            errors.append(f"Row {idx}: truck_id, carrier, and eta are required.")
            continue

        norm_id = truck_id.strip().upper()
        if norm_id in seen_ids:
            errors.append(f"Row {idx}: duplicate truck_id '{norm_id}'.")
            continue

        raw_svc = row.get("service_mins", "")
        parsed_truck, err = _validate_and_build_truck(
            truck_id=truck_id,
            carrier=carrier,
            trailer_type=row.get("trailer_type", ""),
            cargo_type=row.get("cargo_type") or "General Freight",
            operation=row.get("operation", ""),
            priority=row.get("priority", ""),
            eta=eta,
            service_mins=raw_svc if raw_svc else 40,
            notes=row.get("notes", ""),
        )
        if err is not None or parsed_truck is None:
            errors.append(f"Row {idx}: {err}")
            continue

        seen_ids.add(norm_id)
        trucks.append(parsed_truck)

    if not trucks and not errors:
        errors.append("CSV contained a header but no truck rows.")
    return trucks, errors


def filter_trucks(
    trucks: list[dict[str, Any]],
    statuses: list[str] | None = None,
    priorities: list[str] | None = None,
    trailer_types: list[str] | None = None,
    cargo_types: list[str] | None = None,
    search_query: str = "",
) -> list[dict[str, Any]]:
    """Filter trucks by status, priority, trailer type, cargo type, and search query."""
    query = search_query.strip().lower()
    results = []
    for truck in trucks:
        if statuses is not None and truck["status"] not in statuses:
            continue
        if priorities is not None and truck["priority"] not in priorities:
            continue
        if trailer_types is not None and truck["trailer_type"] not in trailer_types:
            continue
        if cargo_types is not None and truck["cargo_type"] not in cargo_types:
            continue
        if query and query not in truck["truck_id"].lower() and query not in truck["carrier"].lower():
            continue
        results.append(truck)
    return results


def compute_kpis(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
    *,
    _yardiq_schedule: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute summary yard KPIs and average waiting-time estimates."""
    total_docks = len(docks)
    available_docks = sum(1 for d in docks if d["status"] == "Available")
    occupied_docks = sum(1 for d in docks if d["status"] == "Occupied")
    offline_docks = sum(1 for d in docks if d["status"] in ("Maintenance", "Breakdown"))
    breakdown_docks = sum(1 for d in docks if d["status"] == "Breakdown")
    operational_docks = total_docks - offline_docks
    utilization_pct = round((occupied_docks / operational_docks) * 100) if operational_docks > 0 else 0

    waiting_trucks = sum(1 for t in trucks if t["status"] == "Waiting")
    urgent_waiting = sum(
        1 for t in trucks if t["status"] == "Waiting" and t["priority"] == "Urgent"
    )
    docked_trucks = sum(1 for t in trucks if t["status"] == "Docked")
    completed_trucks = sum(1 for t in trucks if t["status"] == "Completed")

    sched = (
        _yardiq_schedule
        if _yardiq_schedule is not None
        else _simulate_queue_schedule(trucks, docks, mode="yardiq")
    )

    return {
        "total_docks": total_docks,
        "available_docks": available_docks,
        "occupied_docks": occupied_docks,
        "offline_docks": offline_docks,
        "breakdown_docks": breakdown_docks,
        "utilization_pct": utilization_pct,
        "waiting_trucks": waiting_trucks,
        "urgent_waiting": urgent_waiting,
        "docked_trucks": docked_trucks,
        "completed_trucks": completed_trucks,
        "avg_wait_mins": sched["avg_wait_mins"],
        "urgent_avg_wait_mins": sched["urgent_avg_wait_mins"],
    }
