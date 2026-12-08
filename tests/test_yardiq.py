"""Unit and Streamlit UI tests for the YARDIQ Dock Supervisor dashboard."""

from __future__ import annotations

from pathlib import Path
import unittest

from yard_logic import (
    SAMPLE_CSV_TEMPLATE,
    add_truck_arrival,
    assign_truck_to_dock,
    auto_assign_next_truck,
    compare_fcfs_vs_yardiq,
    compute_kpis,
    estimate_wait_times,
    filter_trucks,
    get_initial_state,
    parse_trucks_csv,
    recommend_dock_for_truck,
    release_dock,
    restore_dock,
    set_dock_maintenance,
    simulate_dock_breakdown,
    smart_allocate_all,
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
