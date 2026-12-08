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
    for item in items:
        if item[key] == value:
            return item
    return None


def _eta_to_minutes(eta: str) -> int:
    """Convert HH:MM string to minutes since midnight for sorting; fallback to high value."""
    parts = eta.strip().split(":")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return int(parts[0]) * 60 + int(parts[1])
    return 9999


def is_valid_eta(eta: str) -> bool:
    """Validate HH:MM 24-hour time string."""
    parts = eta.strip().split(":")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return False
    hours, mins = int(parts[0]), int(parts[1])
    return 0 <= hours <= 23 and 0 <= mins <= 59


def is_dock_compatible(truck: dict[str, Any], dock: dict[str, Any]) -> tuple[bool, str]:
    """Check both trailer type and cargo compatibility for a truck-dock pair."""
    if truck["trailer_type"] not in dock["supported_types"]:
        supported = ", ".join(dock["supported_types"])
        return (
            False,
            f"Incompatible trailer: {truck['truck_id']} ({truck['trailer_type']}) "
            f"cannot use {dock['dock_id']} (supports: {supported}).",
        )
    if truck["cargo_type"] not in dock["supported_cargo"]:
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
        return None, "All docks are currently occupied or offline."
    compatible = [d for d in available if is_dock_compatible(truck, d)[0]]
    if not compatible:
        return (
            None,
            f"No available dock supports {truck['trailer_type']} + {truck['cargo_type']}.",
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
    """Assign a waiting truck to a compatible available dock."""
    truck = _find_by_id(trucks, "truck_id", truck_id)
    if truck is None:
        return False, f"Truck '{truck_id}' not found."
    if truck["status"] != "Waiting":
        return False, f"Truck '{truck_id}' is '{truck['status']}', not Waiting."

    dock = _find_by_id(docks, "dock_id", dock_id)
    if dock is None:
        return False, f"Dock '{dock_id}' not found."
    if dock["status"] != "Available":
        return False, f"Dock '{dock_id}' is currently '{dock['status']}'."

    compatible, compat_reason = is_dock_compatible(truck, dock)
    if not compatible:
        return False, compat_reason

    available_compat = [
        d for d in docks if d["status"] == "Available" and is_dock_compatible(truck, d)[0]
    ]
    selection_reason = reason or explain_dock_selection(truck, dock, available_compat)

    truck["status"] = "Docked"
    truck["assigned_dock"] = dock_id
    truck["allocation_reason"] = selection_reason
    dock["status"] = "Occupied"
    dock["assigned_truck"] = truck_id
    dock["remaining_mins"] = int(truck.get("service_mins", 40))
    return (
        True,
        f"Assigned {truck_id} ({truck['priority']} | {truck['cargo_type']}) to {dock_id} ({dock['zone']}). Reason: {selection_reason}",
    )


def _rank_waiting_yardiq(trucks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order waiting trucks by priority, then ETA ascending, then truck ID."""
    waiting = [t for t in trucks if t["status"] == "Waiting"]
    return sorted(
        waiting,
        key=lambda t: (
            PRIORITY_RANK.get(t["priority"], 99),
            _eta_to_minutes(t["eta"]),
            t["truck_id"],
        ),
    )


def _find_best_dock(truck: dict[str, Any], docks: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the tightest compatible available dock for a truck."""
    candidates = [
        d for d in docks if d["status"] == "Available" and is_dock_compatible(truck, d)[0]
    ]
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
    """Release an occupied dock, marking its truck as Completed or returning it to Waiting."""
    dock = _find_by_id(docks, "dock_id", dock_id)
    if dock is None:
        return False, f"Dock '{dock_id}' not found."
    if dock["status"] != "Occupied" or not dock["assigned_truck"]:
        return False, f"Dock '{dock_id}' is not currently occupied."

    truck_id = dock["assigned_truck"]
    truck = _find_by_id(trucks, "truck_id", truck_id)
    if truck is not None:
        truck["assigned_dock"] = None
        truck["status"] = "Completed" if mark_completed else "Waiting"
        if not mark_completed:
            truck["allocation_reason"] = f"Returned to queue from {dock_id}."

    dock["status"] = "Available"
    dock["assigned_truck"] = None
    dock["remaining_mins"] = 0
    outcome = "completed" if mark_completed else "returned to Waiting queue"
    return True, f"Released {dock_id}; {truck_id} {outcome}."


def set_dock_maintenance(
    docks: list[dict[str, Any]],
    dock_id: str,
    maintenance: bool,
) -> tuple[bool, str]:
    """Toggle a non-occupied dock between Available and Maintenance."""
    dock = _find_by_id(docks, "dock_id", dock_id)
    if dock is None:
        return False, f"Dock '{dock_id}' not found."
    if dock["status"] == "Occupied":
        return False, f"Release {dock_id} before changing maintenance status."

    if maintenance:
        if dock["status"] == "Maintenance":
            return False, f"{dock_id} is already in Maintenance."
        dock["status"] = "Maintenance"
        dock["remaining_mins"] = 0
        return True, f"{dock_id} placed into Maintenance."

    if dock["status"] == "Available":
        return False, f"{dock_id} is already Available."
    dock["status"] = "Available"
    dock["remaining_mins"] = 0
    return True, f"{dock_id} restored to Available."


def restore_dock(docks: list[dict[str, Any]], dock_id: str) -> tuple[bool, str]:
    """Restore a Breakdown or Maintenance dock back to Available."""
    return set_dock_maintenance(docks, dock_id, maintenance=False)


def simulate_dock_breakdown(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
    dock_id: str,
) -> tuple[bool, str, list[str]]:
    """Simulate sudden dock breakdown, displace any assigned truck, and auto-reschedule."""
    dock = _find_by_id(docks, "dock_id", dock_id)
    if dock is None:
        return False, f"Dock '{dock_id}' not found.", []
    if dock["status"] == "Breakdown":
        return False, f"{dock_id} is already in Breakdown state.", []

    events: list[str] = []
    displaced_id = dock["assigned_truck"]
    if dock["status"] == "Occupied" and displaced_id:
        truck = _find_by_id(trucks, "truck_id", displaced_id)
        if truck is not None:
            truck["status"] = "Waiting"
            truck["assigned_dock"] = None
            truck["allocation_reason"] = f"Displaced by {dock_id} breakdown; awaiting rescheduling."
            note_tag = f"[Rescheduled from {dock_id} breakdown]"
            if note_tag not in truck["notes"]:
                truck["notes"] = f"{truck['notes']} {note_tag}".strip()
        events.append(f"Breakdown at {dock_id}: displaced {displaced_id} back to Waiting queue.")
    else:
        events.append(f"Breakdown triggered at {dock_id} ({dock['zone']}).")

    dock["status"] = "Breakdown"
    dock["assigned_truck"] = None
    dock["remaining_mins"] = 0

    if displaced_id:
        displaced_truck = _find_by_id(trucks, "truck_id", displaced_id)
        if displaced_truck is not None:
            best_dock = _find_best_dock(displaced_truck, docks)
            if best_dock is not None:
                ok, assign_msg = assign_truck_to_dock(
                    trucks, docks, displaced_id, best_dock["dock_id"]
                )
                if ok:
                    events.append(f"Auto-rescheduled: {assign_msg}")
            else:
                events.append(
                    f"No compatible available dock for {displaced_id}; remains Waiting in priority queue."
                )

    _, _, extra_events = smart_allocate_all(trucks, docks)
    events.extend(extra_events)

    summary = f"Simulated breakdown on {dock_id}; {len(events)} rescheduling event(s) logged."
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
    clean_id = truck_id.strip().upper()
    clean_carrier = carrier.strip()
    clean_eta = eta.strip()

    if not clean_id:
        return False, "Truck ID is required."
    if not clean_carrier:
        return False, "Carrier name is required."
    if not clean_eta or not is_valid_eta(clean_eta):
        return False, "Valid ETA (HH:MM, 00:00-23:59) is required."
    if any(t["truck_id"].upper() == clean_id for t in trucks):
        return False, f"Truck ID '{clean_id}' already exists."
    if trailer_type not in TRAILER_TYPES:
        return False, f"Invalid trailer type '{trailer_type}'."
    if cargo_type not in CARGO_TYPES:
        return False, f"Invalid cargo type '{cargo_type}'."
    if operation not in OPERATIONS:
        return False, f"Invalid operation '{operation}'."
    if priority not in PRIORITIES:
        return False, f"Invalid priority '{priority}'."

    trucks.append(
        {
            "truck_id": clean_id,
            "carrier": clean_carrier,
            "trailer_type": trailer_type,
            "cargo_type": cargo_type,
            "operation": operation,
            "priority": priority,
            "eta": clean_eta,
            "service_mins": max(10, int(service_mins)),
            "status": "Waiting",
            "assigned_dock": None,
            "notes": notes.strip(),
        }
    )
    return True, f"Logged arrival {clean_id} ({clean_carrier}, {cargo_type}) into Waiting queue."


def _simulate_queue_schedule(
    trucks: list[dict[str, Any]],
    docks: list[dict[str, Any]],
    mode: str,
) -> dict[str, Any]:
    """Simulate waiting queue execution under 'yardiq' or 'fcfs' dispatch rules."""
    operational_docks = [
        d for d in docks if d["status"] in ("Available", "Occupied")
    ]
    dock_free_at: dict[str, int] = {
        d["dock_id"]: (int(d.get("remaining_mins", 25)) if d["status"] == "Occupied" else 0)
        for d in operational_docks
    }

    waiting = [t for t in trucks if t["status"] == "Waiting"]
    if mode == "fcfs":
        ordered = sorted(waiting, key=lambda t: (_eta_to_minutes(t["eta"]), t["truck_id"]))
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
            estimates[truck["truck_id"]] = {
                "est_wait_mins": None,
                "projected_dock": "No compatible dock",
                "reason": f"No operational dock supports {truck['trailer_type']} + {truck['cargo_type']}.",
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
            reason = explain_dock_selection(truck, chosen, tied_docks)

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
) -> dict[str, Any]:
    """Compare FCFS (by ETA) vs YARDIQ (priority + cargo/trailer fit) on the current queue."""
    fcfs = _simulate_queue_schedule(trucks, docks, mode="fcfs")
    yardiq = _simulate_queue_schedule(trucks, docks, mode="yardiq")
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
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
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
        row = {k.strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
        truck_id = row.get("truck_id", "").upper()
        carrier = row.get("carrier", "")
        trailer_type = row.get("trailer_type", "")
        cargo_type = row.get("cargo_type") or "General Freight"
        operation = row.get("operation", "")
        priority = row.get("priority", "")
        eta = row.get("eta", "")
        notes = row.get("notes", "")
        raw_svc = row.get("service_mins", "")

        if not truck_id or not carrier or not eta:
            errors.append(f"Row {idx}: truck_id, carrier, and eta are required.")
            continue
        if not is_valid_eta(eta):
            errors.append(f"Row {idx}: invalid ETA '{eta}' (expected HH:MM).")
            continue
        if truck_id in seen_ids:
            errors.append(f"Row {idx}: duplicate truck_id '{truck_id}'.")
            continue
        if trailer_type not in TRAILER_TYPES:
            errors.append(f"Row {idx}: invalid trailer_type '{trailer_type}'.")
            continue
        if cargo_type not in CARGO_TYPES:
            errors.append(f"Row {idx}: invalid cargo_type '{cargo_type}'.")
            continue
        if operation not in OPERATIONS:
            errors.append(f"Row {idx}: invalid operation '{operation}'.")
            continue
        if priority not in PRIORITIES:
            errors.append(f"Row {idx}: invalid priority '{priority}'.")
            continue

        try:
            service_mins = max(10, int(raw_svc)) if raw_svc else 40
        except ValueError:
            errors.append(f"Row {idx}: invalid service_mins '{raw_svc}'.")
            continue

        seen_ids.add(truck_id)
        trucks.append(
            {
                "truck_id": truck_id,
                "carrier": carrier,
                "trailer_type": trailer_type,
                "cargo_type": cargo_type,
                "operation": operation,
                "priority": priority,
                "eta": eta,
                "service_mins": service_mins,
                "status": "Waiting",
                "assigned_dock": None,
                "notes": notes,
            }
        )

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


def compute_kpis(trucks: list[dict[str, Any]], docks: list[dict[str, Any]]) -> dict[str, Any]:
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

    sched = _simulate_queue_schedule(trucks, docks, mode="yardiq")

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
