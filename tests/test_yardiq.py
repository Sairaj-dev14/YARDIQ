"""Unit and Streamlit UI tests for the YARDIQ Dock Supervisor dashboard."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

from yard_logic import (
    MAX_CARRIER_LEN,
    MAX_CSV_BYTES,
    MAX_ID_LEN,
    MAX_NOTES_LEN,
    SAMPLE_CSV_TEMPLATE,
    _simulate_queue_schedule,
    add_truck_arrival,
    assign_truck_to_dock,
    auto_assign_next_truck,
    compare_fcfs_vs_yardiq,
    compute_kpis,
    estimate_wait_times,
    filter_trucks,
    get_initial_state,
    is_dock_compatible,
    is_valid_eta,
    normalize_eta,
    parse_trucks_csv,
    recommend_dock_for_truck,
    release_dock,
    restore_dock,
    set_dock_maintenance,
    simulate_dock_breakdown,
    smart_allocate_all,
    validate_yard_state,
)

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


class YardLogicTests(unittest.TestCase):
    """Verify rule-based allocation, wait estimation, comparison, breakdown, CSV, and edge cases."""

    def test_initial_state_consistency(self) -> None:
        trucks, docks = get_initial_state()
        kpis = compute_kpis(trucks, docks)
        self.assertEqual(kpis["total_docks"], 6)
        self.assertEqual(kpis["available_docks"], 3)
        self.assertEqual(kpis["occupied_docks"], 2)
        self.assertEqual(kpis["offline_docks"], 1)
        self.assertEqual(kpis["waiting_trucks"], 4)
        self.assertEqual(kpis["docked_trucks"], 2)
        self.assertEqual(kpis["completed_trucks"], 1)

    def test_assign_rejects_incompatible_trailer_and_cargo(self) -> None:
        trucks, docks = get_initial_state()
        ok, msg = assign_truck_to_dock(trucks, docks, "TRK-103", "D-02")
        self.assertFalse(ok)
        self.assertIn("Incompatible trailer", msg)

        add_truck_arrival(
            trucks,
            truck_id="TRK-190",
            carrier="HazChem",
            trailer_type="Dry Van",
            operation="Inbound",
            priority="Urgent",
            eta="09:05",
            cargo_type="Hazmat",
        )
        ok_cargo, msg_cargo = assign_truck_to_dock(trucks, docks, "TRK-190", "D-02")
        self.assertFalse(ok_cargo)
        self.assertIn("Incompatible cargo", msg_cargo)

    def test_no_compatible_dock_edge_case(self) -> None:
        trucks, docks = get_initial_state()
        # Flatbed + Cold Chain has no compatible dock in yard
        ok, _ = add_truck_arrival(
            trucks,
            truck_id="TRK-999",
            carrier="OddLoad",
            trailer_type="Flatbed",
            operation="Inbound",
            priority="Urgent",
            eta="08:05",
            cargo_type="Cold Chain",
        )
        self.assertTrue(ok)
        odd_truck = next(t for t in trucks if t["truck_id"] == "TRK-999")
        rec_dock, reason = recommend_dock_for_truck(odd_truck, docks)
        self.assertIsNone(rec_dock)
        self.assertIn("No available dock supports", reason)

        estimates = estimate_wait_times(trucks, docks)
        self.assertIsNone(estimates["TRK-999"]["est_wait_mins"])
        self.assertEqual(estimates["TRK-999"]["projected_dock"], "No compatible dock")

    def test_all_docks_occupied_edge_case(self) -> None:
        trucks, docks = get_initial_state()
        ok_all, _, _ = smart_allocate_all(trucks, docks)
        self.assertTrue(ok_all)
        # All 3 available docks (D-02, D-04, D-06) are now occupied, D-05 is Maintenance
        self.assertFalse(any(d["status"] == "Available" for d in docks))

        ok_next, msg_next = auto_assign_next_truck(trucks, docks)
        self.assertFalse(ok_next)
        self.assertEqual(msg_next, "No available docks right now.")

        ok_smart, msg_smart, events = smart_allocate_all(trucks, docks)
        self.assertFalse(ok_smart)
        self.assertEqual(msg_smart, "No available docks right now.")
        self.assertEqual(events, [])

        # Remaining waiting truck TRK-106 still gets queued wait estimate > 0 behind occupied docks
        estimates = estimate_wait_times(trucks, docks)
        self.assertGreater(estimates["TRK-106"]["est_wait_mins"], 0)

    def test_empty_queue_edge_case(self) -> None:
        trucks, docks = get_initial_state()
        trucks = [t for t in trucks if t["status"] != "Waiting"]
        ok_next, msg_next = auto_assign_next_truck(trucks, docks)
        self.assertFalse(ok_next)
        self.assertEqual(msg_next, "No waiting trucks in the queue.")

        ok_smart, msg_smart, events = smart_allocate_all(trucks, docks)
        self.assertFalse(ok_smart)
        self.assertEqual(msg_smart, "No waiting trucks in the queue.")
        self.assertEqual(events, [])

        self.assertEqual(estimate_wait_times(trucks, docks), {})
        comp = compare_fcfs_vs_yardiq(trucks, docks)
        self.assertEqual(comp["fcfs"]["scheduled_count"], 0)
        self.assertEqual(comp["yardiq"]["scheduled_count"], 0)

    def test_multiple_urgent_trucks_ordering(self) -> None:
        _, docks = get_initial_state()
        trucks = []
        add_truck_arrival(trucks, "TRK-LOW", "LowCo", "Dry Van", "Inbound", "Low", "07:30")
        add_truck_arrival(trucks, "TRK-U2", "UrgTwo", "Dry Van", "Inbound", "Urgent", "09:00")
        add_truck_arrival(trucks, "TRK-U1", "UrgOne", "Dry Van", "Inbound", "Urgent", "08:15")
        add_truck_arrival(trucks, "TRK-STD", "StdCo", "Dry Van", "Inbound", "Standard", "08:00")

        # First auto-assign should pick earliest Urgent (TRK-U1 at 08:15)
        ok1, msg1 = auto_assign_next_truck(trucks, docks)
        self.assertTrue(ok1)
        self.assertIn("TRK-U1", msg1)
        # Second auto-assign should pick second Urgent (TRK-U2 at 09:00) before earlier Standard/Low
        ok2, msg2 = auto_assign_next_truck(trucks, docks)
        self.assertTrue(ok2)
        self.assertIn("TRK-U2", msg2)

    def test_smart_allocate_all_and_wait_estimation(self) -> None:
        trucks, docks = get_initial_state()
        estimates = estimate_wait_times(trucks, docks)
        self.assertEqual(estimates["TRK-103"]["est_wait_mins"], 0)
        self.assertEqual(estimates["TRK-103"]["projected_dock"], "D-06")
        self.assertIn("Reason:", f"Reason: {estimates['TRK-103']['reason']}")
        self.assertGreater(estimates["TRK-106"]["est_wait_mins"], 0)

        ok, _, events = smart_allocate_all(trucks, docks)
        self.assertTrue(ok)
        self.assertEqual(len(events), 3)
        self.assertTrue(all("Reason:" in e for e in events))
        docked_map = {t["truck_id"]: t["assigned_dock"] for t in trucks if t["status"] == "Docked"}
        self.assertEqual(docked_map["TRK-103"], "D-06")
        self.assertEqual(docked_map["TRK-105"], "D-04")
        self.assertEqual(docked_map["TRK-104"], "D-02")

    def test_fcfs_vs_yardiq_comparison(self) -> None:
        trucks, docks = get_initial_state()
        comp = compare_fcfs_vs_yardiq(trucks, docks)
        fcfs = comp["fcfs"]
        yardiq = comp["yardiq"]
        self.assertGreaterEqual(comp["urgent_wait_saved_mins"], 0.0)
        self.assertEqual(yardiq["urgent_avg_wait_mins"], 0.0)
        self.assertEqual(fcfs["scheduled_count"], yardiq["scheduled_count"])

    def test_dock_breakdown_and_no_compatible_reassignment(self) -> None:
        trucks, docks = get_initial_state()
        # D-01 breakdown -> TRK-101 displaced and auto-rescheduled to D-02
        ok, _, events = simulate_dock_breakdown(trucks, docks, "D-01")
        self.assertTrue(ok)
        self.assertTrue(any("displaced TRK-101" in e for e in events))
        self.assertTrue(any("Auto-rescheduled" in e and "TRK-101" in e for e in events))

        d01 = next(d for d in docks if d["dock_id"] == "D-01")
        self.assertEqual(d01["status"], "Breakdown")
        trk101 = next(t for t in trucks if t["truck_id"] == "TRK-101")
        self.assertEqual(trk101["status"], "Docked")

        ok_restore, _ = restore_dock(docks, "D-01")
        self.assertTrue(ok_restore)
        self.assertEqual(d01["status"], "Available")

        # Breakdown when no compatible available dock exists (put D-04 into Maintenance, then break D-03)
        set_dock_maintenance(docks, "D-04", maintenance=True)
        ok_b2, _, events_b2 = simulate_dock_breakdown(trucks, docks, "D-03")
        self.assertTrue(ok_b2)
        self.assertTrue(any("No compatible available dock for TRK-102" in e for e in events_b2))
        self.assertEqual(next(t for t in trucks if t["truck_id"] == "TRK-102")["status"], "Waiting")

    def test_release_and_maintenance(self) -> None:
        trucks, docks = get_initial_state()
        ok, _ = release_dock(trucks, docks, "D-01", mark_completed=False)
        self.assertTrue(ok)
        self.assertEqual(next(t for t in trucks if t["truck_id"] == "TRK-101")["status"], "Waiting")

        ok_maint, _ = set_dock_maintenance(docks, "D-03", maintenance=True)
        self.assertFalse(ok_maint)
        ok_auto, _ = auto_assign_next_truck(trucks, docks)
        self.assertTrue(ok_auto)

    def test_csv_upload_validation_and_duplicates(self) -> None:
        trucks, errors = parse_trucks_csv(SAMPLE_CSV_TEMPLATE)
        self.assertEqual(errors, [])
        self.assertEqual(len(trucks), 5)
        self.assertEqual(trucks[3]["cargo_type"], "Hazmat")

        # Missing required columns
        bad_cols_trucks, bad_cols_err = parse_trucks_csv("truck_id,carrier\nTRK-1,BadCo\n")
        self.assertEqual(bad_cols_trucks, [])
        self.assertTrue(bad_cols_err)

        # Duplicate truck IDs in CSV
        dup_csv = (
            "truck_id,carrier,trailer_type,cargo_type,operation,priority,eta\n"
            "TRK-1,CoA,Dry Van,General Freight,Inbound,Standard,08:00\n"
            "trk-1,CoB,Dry Van,General Freight,Inbound,Urgent,08:30\n"
        )
        _, dup_err = parse_trucks_csv(dup_csv)
        self.assertTrue(any("duplicate truck_id" in e for e in dup_err))

        # Invalid ETA and invalid trailer
        bad_vals_csv = (
            "truck_id,carrier,trailer_type,cargo_type,operation,priority,eta,service_mins\n"
            "TRK-2,CoA,Tanker,General Freight,Inbound,Standard,25:99,abc\n"
        )
        _, bad_vals_err = parse_trucks_csv(bad_vals_csv)
        self.assertTrue(bad_vals_err)

        # Empty CSV
        empty_trucks, empty_err = parse_trucks_csv("")
        self.assertEqual(empty_trucks, [])
        self.assertTrue(empty_err)

    def test_add_truck_duplicate_and_invalid_eta(self) -> None:
        trucks, _ = get_initial_state()
        ok_eta, _ = add_truck_arrival(
            trucks, "TRK-108", "NorthStar", "Dry Van", "Inbound", "Urgent", "99:99"
        )
        self.assertFalse(ok_eta)

        ok, _ = add_truck_arrival(
            trucks,
            truck_id="trk-108",
            carrier="NorthStar",
            trailer_type="Dry Van",
            operation="Inbound",
            priority="Urgent",
            eta="10:00",
            cargo_type="Hazmat",
            service_mins=45,
        )
        self.assertTrue(ok)
        ok_dup, dup_msg = add_truck_arrival(
            trucks, "TRK-108", "DupCo", "Dry Van", "Inbound", "Standard", "10:15"
        )
        self.assertFalse(ok_dup)
        self.assertIn("already exists", dup_msg)

        filtered = filter_trucks(trucks, cargo_types=["Hazmat"], search_query="northstar")
        self.assertEqual([t["truck_id"] for t in filtered], ["TRK-108"])

    def test_validate_yard_state_rejects_corrupted_invariants(self) -> None:
        trucks, docks = get_initial_state()
        ok, _ = validate_yard_state(trucks, docks)
        self.assertTrue(ok)

        # Duplicate dock_id
        dup_docks = [*docks, dict(docks[1])]
        ok_dup_d, msg_dup_d = validate_yard_state(trucks, dup_docks)
        self.assertFalse(ok_dup_d)
        self.assertIn("Duplicate dock_id", msg_dup_d)

        # Case-insensitive duplicate truck_id
        bad_trucks = [*trucks, {**trucks[2], "truck_id": "trk-103"}]
        ok_dup_t, msg_dup_t = validate_yard_state(bad_trucks, docks)
        self.assertFalse(ok_dup_t)
        self.assertIn("Duplicate truck_id", msg_dup_t)

        # Available dock with stale assigned_truck
        stale_trucks, stale_docks = get_initial_state()
        stale_docks[1]["assigned_truck"] = "TRK-104"
        ok_stale, _ = validate_yard_state(stale_trucks, stale_docks)
        self.assertFalse(ok_stale)

        # Occupied dock referencing missing truck
        orphan_trucks, orphan_docks = get_initial_state()
        orphan_docks[0]["assigned_truck"] = "TRK-MISSING"
        ok_orphan, msg_orphan = validate_yard_state(orphan_trucks, orphan_docks)
        self.assertFalse(ok_orphan)
        self.assertIn("unknown truck", msg_orphan)

        # Two docks claiming the same truck
        double_trucks, double_docks = get_initial_state()
        double_docks[1]["status"] = "Occupied"
        double_docks[1]["assigned_truck"] = "TRK-101"
        ok_double, msg_double = validate_yard_state(double_trucks, double_docks)
        self.assertFalse(ok_double)
        self.assertIn("multiple docks", msg_double)

    def test_assign_prevents_duplicate_and_occupied_reuse(self) -> None:
        trucks, docks = get_initial_state()
        # Docked truck cannot be assigned again
        ok_docked, msg_docked = assign_truck_to_dock(trucks, docks, "TRK-101", "D-02")
        self.assertFalse(ok_docked)
        self.assertIn("not Waiting", msg_docked)

        # Occupied dock cannot receive another truck
        ok_occ, msg_occ = assign_truck_to_dock(trucks, docks, "TRK-104", "D-01")
        self.assertFalse(ok_occ)
        self.assertIn("Occupied", msg_occ)

        # Inconsistent waiting truck with pre-set assigned_dock is rejected
        trucks[3]["assigned_dock"] = "D-02"
        ok_conflict, _ = assign_truck_to_dock(trucks, docks, "TRK-104", "D-02")
        self.assertFalse(ok_conflict)

    def test_strict_dock_transitions_and_release_guards(self) -> None:
        trucks, docks = get_initial_state()
        # Break D-01, then verify Maintenance cannot bypass restore
        ok_b, _, _ = simulate_dock_breakdown(trucks, docks, "D-01")
        self.assertTrue(ok_b)
        ok_m_on, msg_m_on = set_dock_maintenance(docks, "D-01", maintenance=True)
        self.assertFalse(ok_m_on)
        self.assertIn("Breakdown", msg_m_on)
        ok_m_off, msg_m_off = set_dock_maintenance(docks, "D-01", maintenance=False)
        self.assertFalse(ok_m_off)
        self.assertIn("restore", msg_m_off)

        # Cannot restore an Available or Occupied dock
        ok_r_avail, _ = restore_dock(docks, "D-04")
        self.assertFalse(ok_r_avail)
        ok_r_occ, _ = restore_dock(docks, "D-03")
        self.assertFalse(ok_r_occ)

        # Release rejects orphaned dock reference without silently discarding dock state
        docks[2]["assigned_truck"] = "TRK-NOPE"
        ok_rel, msg_rel = release_dock(trucks, docks, "D-03", mark_completed=True)
        self.assertFalse(ok_rel)
        self.assertIn("not found", msg_rel)
        self.assertEqual(docks[2]["status"], "Occupied")

    def test_breakdown_respects_urgent_priority_over_displaced_standard_truck(self) -> None:
        trucks = [
            {
                "truck_id": "TRK-STD",
                "carrier": "StdCo",
                "trailer_type": "Dry Van",
                "cargo_type": "General Freight",
                "operation": "Inbound",
                "priority": "Standard",
                "eta": "08:00",
                "service_mins": 30,
                "status": "Docked",
                "assigned_dock": "D-01",
                "notes": None,
            },
            {
                "truck_id": "TRK-URG",
                "carrier": "UrgCo",
                "trailer_type": "Dry Van",
                "cargo_type": "General Freight",
                "operation": "Inbound",
                "priority": "Urgent",
                "eta": "09:00",
                "service_mins": 30,
                "status": "Waiting",
                "assigned_dock": None,
                "notes": "",
            },
        ]
        docks = [
            {
                "dock_id": "D-01",
                "zone": "North",
                "supported_types": ["Dry Van"],
                "supported_cargo": ["General Freight"],
                "status": "Occupied",
                "assigned_truck": "TRK-STD",
                "remaining_mins": 15,
            },
            {
                "dock_id": "D-02",
                "zone": "North",
                "supported_types": ["Dry Van"],
                "supported_cargo": ["General Freight"],
                "status": "Available",
                "assigned_truck": None,
                "remaining_mins": 0,
            },
        ]

        ok, _, events = simulate_dock_breakdown(trucks, docks, "D-01")
        self.assertTrue(ok)
        urg = next(t for t in trucks if t["truck_id"] == "TRK-URG")
        std = next(t for t in trucks if t["truck_id"] == "TRK-STD")
        self.assertEqual(urg["status"], "Docked")
        self.assertEqual(urg["assigned_dock"], "D-02")
        self.assertEqual(std["status"], "Waiting")
        self.assertIsNone(std["assigned_dock"])
        self.assertTrue(any("No compatible available dock for TRK-STD" in e for e in events))

    def test_eta_normalization_and_service_duration_validation(self) -> None:
        self.assertEqual(normalize_eta("8:05"), "08:05")
        self.assertFalse(is_valid_eta("8:5"))
        self.assertFalse(is_valid_eta("25:00"))
        self.assertFalse(is_valid_eta("12:²0"))

        trucks, _ = get_initial_state()
        for bad_svc in (0, -10, 5, 2000, True):
            ok_svc, msg_svc = add_truck_arrival(
                trucks,
                truck_id="TRK-BAD-SVC",
                carrier="TestCo",
                trailer_type="Dry Van",
                operation="Inbound",
                priority="Standard",
                eta="8:05",
                service_mins=bad_svc,
            )
            self.assertFalse(ok_svc)
            self.assertIn("service_mins", msg_svc)

        ok_good, _ = add_truck_arrival(
            trucks,
            truck_id="TRK-805",
            carrier="TestCo",
            trailer_type="Dry Van",
            operation="Inbound",
            priority="Standard",
            eta="8:05",
            service_mins=25,
        )
        self.assertTrue(ok_good)
        added = next(t for t in trucks if t["truck_id"] == "TRK-805")
        self.assertEqual(added["eta"], "08:05")
        self.assertEqual(added["service_mins"], 25)

    def test_csv_bom_extra_columns_and_size_limit(self) -> None:
        bom_csv = "\ufeff" + SAMPLE_CSV_TEMPLATE
        parsed, errors = parse_trucks_csv(bom_csv)
        self.assertEqual(errors, [])
        self.assertEqual(len(parsed), 5)

        extra_col_csv = (
            "truck_id,carrier,trailer_type,cargo_type,operation,priority,eta,service_mins\n"
            "TRK-1,CoA,Dry Van,General Freight,Inbound,Standard,08:00,30,EXTRA_DATA\n"
        )
        _, extra_errs = parse_trucks_csv(extra_col_csv)
        self.assertTrue(any("extra column" in e for e in extra_errs))

        oversized_csv = "truck_id,carrier,trailer_type,operation,priority,eta\n" + ("A" * (MAX_CSV_BYTES + 10))
        _, size_errs = parse_trucks_csv(oversized_csv)
        self.assertTrue(any("size limit" in e for e in size_errs))

    def test_incompatibility_and_recommendation_explanations(self) -> None:
        trucks, docks = get_initial_state()
        trk103 = next(t for t in trucks if t["truck_id"] == "TRK-103")
        d02 = next(d for d in docks if d["dock_id"] == "D-02")
        ok, reason = is_dock_compatible(trk103, d02)
        self.assertFalse(ok)
        self.assertIn("Incompatible trailer and cargo", reason)

        # Put D-04 in Maintenance so TRK-105 sees helpful hint about D-03 (Occupied) and D-04 (Maintenance)
        set_dock_maintenance(docks, "D-04", maintenance=True)
        trk105 = next(t for t in trucks if t["truck_id"] == "TRK-105")
        rec, rec_reason = recommend_dock_for_truck(trk105, docks)
        self.assertIsNone(rec)
        self.assertIn("D-03 (Occupied)", rec_reason)
        self.assertIn("D-04 (Maintenance)", rec_reason)

    def test_security_length_and_control_char_validation(self) -> None:
        trucks, docks = get_initial_state()
        ok_ctrl, _ = add_truck_arrival(
            trucks, "TRK-\x001", "Co", "Dry Van", "Inbound", "Standard", "09:00"
        )
        self.assertFalse(ok_ctrl)

        ok_long_id, _ = add_truck_arrival(
            trucks, "T" * (MAX_ID_LEN + 1), "Co", "Dry Van", "Inbound", "Standard", "09:00"
        )
        self.assertFalse(ok_long_id)

        ok_long_carrier, _ = add_truck_arrival(
            trucks, "TRK-701", "C" * (MAX_CARRIER_LEN + 1), "Dry Van", "Inbound", "Standard", "09:00"
        )
        self.assertFalse(ok_long_carrier)

        ok_long_notes, _ = add_truck_arrival(
            trucks,
            "TRK-702",
            "ValidCo",
            "Dry Van",
            "Inbound",
            "Standard",
            "09:00",
            notes="N" * (MAX_NOTES_LEN + 1),
        )
        self.assertFalse(ok_long_notes)

        bad_trucks = [*trucks]
        bad_trucks[2] = {**bad_trucks[2], "carrier": "Bad\nCarrier"}
        ok_state, _ = validate_yard_state(bad_trucks, docks)
        self.assertFalse(ok_state)

    def test_wait_estimation_queue_context_and_invalid_mode(self) -> None:
        trucks, docks = get_initial_state()
        with self.assertRaises(ValueError):
            _simulate_queue_schedule(trucks, docks, mode="unknown")

        # Occupy all available docks so TRK-106 has queued wait estimate
        smart_allocate_all(trucks, docks)
        estimates = estimate_wait_times(trucks, docks)
        self.assertIn("Queued behind active service", estimates["TRK-106"]["reason"])

        # Re-queueing D-01 returns TRK-101 to Waiting
        ok_requeue, _ = release_dock(trucks, docks, "D-01", mark_completed=False)
        self.assertTrue(ok_requeue)
        self.assertEqual(next(t for t in trucks if t["truck_id"] == "TRK-101")["status"], "Waiting")


@unittest.skipUnless(
    importlib.util.find_spec("streamlit") is not None and Path(APP_PATH).is_file(),
    "Optional legacy Streamlit prototype (streamlit / app.py) is not installed.",
)
class StreamlitAppTests(unittest.TestCase):
    """End-to-end UI tests using Streamlit AppTest."""

    def test_supervisor_dashboard_workflows(self) -> None:
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(APP_PATH, default_timeout=15).run()
        self.assertFalse(at.exception, msg=f"App raised exception: {at.exception}")
        self.assertEqual(len(at.metric), 8)
        self.assertEqual(len(at.dataframe), 2)
        self.assertEqual(len(at.dataframe[1].value), 7)

        # Verify honest status labels and absence of misleading LIVE labels
        all_markdown = "\n".join(m.value for m in at.markdown)
        self.assertIn("DATA SOURCE: SIMULATED (Built-in Sample)", all_markdown)
        self.assertIn("ANALYTICS: COMPUTED", all_markdown)
        self.assertNotIn("ANALYTICS: LIVE", all_markdown)
        self.assertNotIn("DATA FEED: LIVE", all_markdown)

        # Verify explainability elements (dock recommendation + disclaimer)
        self.assertTrue(any("Recommended Dock for" in info.value for info in at.info))
        self.assertTrue(any("not guaranteed real-world savings" in cap.value for cap in at.caption))

        # Rerunning without state change triggers CACHED analytics indicator
        at = at.run()
        self.assertFalse(at.exception)
        self.assertTrue(any("ANALYTICS: CACHED" in m.value for m in at.markdown))

        # Breakdown simulation on D-01 (displaces TRK-101 and auto-reschedules)
        at.selectbox(key="breakdown_dock_select").select("D-01")
        sim_btn = next(b for b in at.button if b.label == "Simulate Breakdown & Reschedule")
        at = sim_btn.click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Simulated breakdown on D-01" in s.value for s in at.success))

        # Restore D-01 from Breakdown
        restore_btn = next(b for b in at.button if b.key == "maint_off_D-01")
        at = restore_btn.click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("restored to Available" in s.value for s in at.success))

        # Smart Allocate All remaining waiting trucks
        smart_btn = next(b for b in at.button if b.label == "Smart Allocate All")
        at = smart_btn.click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Smart-allocated" in s.value for s in at.success))

        # Add a truck via sidebar form
        sidebar_inputs = [ti for ti in at.sidebar.text_input if ti.key != "filter_search"]
        sidebar_inputs[0].set_value("TRK-199")
        sidebar_inputs[1].set_value("Titan Logistics")
        add_btn = next(b for b in at.sidebar.button if b.label == "Add to Waiting Queue")
        at = add_btn.click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("TRK-199" in s.value for s in at.success))
        self.assertEqual(len(at.dataframe[1].value), 8)

        # Reset to Sample Data
        reset_btn = next(b for b in at.sidebar.button if b.label == "Reset to Sample Data")
        at = reset_btn.click().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.dataframe[1].value), 7)


if __name__ == "__main__":
    unittest.main()
