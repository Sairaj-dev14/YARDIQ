"""API endpoint and end-to-end workflow tests for Vercel Python serverless backend."""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from api.index import app
from yard_logic import SAMPLE_CSV_TEMPLATE


class ApiWorkflowTests(unittest.TestCase):
    """Verify FastAPI serverless endpoints reusing yard_logic.py."""

    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_and_initial_state(self) -> None:
        res_health = self.client.get("/api/health")
        self.assertEqual(res_health.status_code, 200)
        self.assertEqual(res_health.json()["status"], "ok")

        res_init = self.client.get("/api/initial")
        self.assertEqual(res_init.status_code, 200)
        data = res_init.json()
        self.assertEqual(data["data_source"], "SIMULATED")
        self.assertEqual(data["kpis"]["available_docks"], 3)
        self.assertEqual(data["kpis"]["waiting_trucks"], 4)
        self.assertIn("TRK-103", data["recommendations"])
        self.assertEqual(data["recommendations"]["TRK-103"]["recommended_dock"], "D-06")

    def test_manual_and_smart_allocation_and_compatibility(self) -> None:
        state = self.client.get("/api/initial").json()

        # Incompatible allocation rejected cleanly
        bad_alloc = self.client.post(
            "/api/allocate",
            json={"trucks": state["trucks"], "docks": state["docks"], "truck_id": "TRK-103", "dock_id": "D-02"},
        ).json()
        self.assertFalse(bad_alloc["ok"])
        self.assertIn("Incompatible trailer", bad_alloc["message"])

        # Smart allocate all assigns TRK-103 -> D-06, TRK-105 -> D-04, TRK-104 -> D-02
        smart = self.client.post(
            "/api/smart-allocate",
            json={"trucks": state["trucks"], "docks": state["docks"]},
        ).json()
        self.assertTrue(smart["ok"])
        self.assertEqual(len(smart["events"]), 3)
        self.assertEqual(smart["kpis"]["available_docks"], 0)
        self.assertEqual(smart["kpis"]["waiting_trucks"], 1)

    def test_breakdown_reassignment_and_restore(self) -> None:
        state = self.client.get("/api/initial").json()
        brk = self.client.post(
            "/api/breakdown",
            json={"trucks": state["trucks"], "docks": state["docks"], "dock_id": "D-01"},
        ).json()
        self.assertTrue(brk["ok"])
        self.assertTrue(any("displaced TRK-101" in e for e in brk["events"]))
        self.assertTrue(any("Auto-rescheduled" in e for e in brk["events"]))

        d01 = next(d for d in brk["docks"] if d["dock_id"] == "D-01")
        self.assertEqual(d01["status"], "Breakdown")

        restored = self.client.post(
            "/api/restore",
            json={"trucks": brk["trucks"], "docks": brk["docks"], "dock_id": "D-01"},
        ).json()
        self.assertTrue(restored["ok"])
        self.assertEqual(next(d for d in restored["docks"] if d["dock_id"] == "D-01")["status"], "Available")

    def test_release_and_maintenance(self) -> None:
        state = self.client.get("/api/initial").json()
        rel = self.client.post(
            "/api/release",
            json={"trucks": state["trucks"], "docks": state["docks"], "dock_id": "D-01", "mark_completed": True},
        ).json()
        self.assertTrue(rel["ok"])
        self.assertEqual(next(t for t in rel["trucks"] if t["truck_id"] == "TRK-101")["status"], "Completed")

        maint = self.client.post(
            "/api/maintenance",
            json={"trucks": rel["trucks"], "docks": rel["docks"], "dock_id": "D-01", "maintenance": True},
        ).json()
        self.assertTrue(maint["ok"])
        self.assertEqual(next(d for d in maint["docks"] if d["dock_id"] == "D-01")["status"], "Maintenance")

    def test_add_truck_duplicate_and_csv_upload_fallback(self) -> None:
        state = self.client.get("/api/initial").json()
        added = self.client.post(
            "/api/trucks",
            json={
                "trucks": state["trucks"],
                "docks": state["docks"],
                "truck_id": "TRK-301",
                "carrier": "Pacific Haul",
                "trailer_type": "Dry Van",
                "cargo_type": "Hazmat",
                "operation": "Inbound",
                "priority": "Urgent",
                "eta": "09:15",
                "service_mins": 45,
                "notes": "Test load",
            },
        ).json()
        self.assertTrue(added["ok"])
        self.assertEqual(len(added["trucks"]), 8)

        dup = self.client.post(
            "/api/trucks",
            json={
                "trucks": added["trucks"],
                "docks": added["docks"],
                "truck_id": "trk-301",
                "carrier": "Dup",
                "trailer_type": "Dry Van",
                "cargo_type": "General Freight",
                "operation": "Inbound",
                "priority": "Standard",
                "eta": "09:30",
            },
        ).json()
        self.assertFalse(dup["ok"])
        self.assertIn("already exists", dup["message"])

        # Valid CSV upload
        csv_ok = self.client.post(
            "/api/csv",
            json={"csv_text": SAMPLE_CSV_TEMPLATE, "filename": "shift.csv"},
        ).json()
        self.assertTrue(csv_ok["ok"])
        self.assertEqual(csv_ok["data_source"], "USER CSV")
        self.assertEqual(len(csv_ok["trucks"]), 5)

        # Invalid CSV triggers fallback to built-in simulated sample data
        csv_bad = self.client.post(
            "/api/csv",
            json={"csv_text": "truck_id,carrier\nBAD-1,NoCols\n", "filename": "broken.csv"},
        ).json()
        self.assertFalse(csv_bad["ok"])
        self.assertEqual(csv_bad["data_source"], "SIMULATED")
        self.assertEqual(len(csv_bad["trucks"]), 7)

        # Sample CSV download endpoint
        sample_dl = self.client.get("/api/csv/sample")
        self.assertEqual(sample_dl.status_code, 200)
        self.assertIn("TRK-201", sample_dl.text)

    def test_auto_assign_priority_eta_and_state_evaluate_and_reset(self) -> None:
        state = self.client.get("/api/initial").json()
        # Urgent TRK-103 (08:40) should be picked ahead of Standard TRK-104 (08:55) & Low TRK-106 (08:30)
        auto1 = self.client.post(
            "/api/auto-assign",
            json={"trucks": state["trucks"], "docks": state["docks"]},
        ).json()
        self.assertTrue(auto1["ok"])
        self.assertIn("TRK-103", auto1["message"])

        # Compatibility endpoint check
        compat_bad = self.client.post(
            "/api/check-compatibility",
            json={"trucks": auto1["trucks"], "docks": auto1["docks"], "truck_id": "TRK-105", "dock_id": "D-02"},
        ).json()
        self.assertFalse(compat_bad["compatible"])

        # Invalid yard state returns HTTP 400
        bad_eval = self.client.post("/api/state/evaluate", json={"trucks": [], "docks": []})
        self.assertEqual(bad_eval.status_code, 400)

        # Reset returns clean sample fallback
        reset = self.client.post("/api/reset").json()
        self.assertTrue(reset["ok"])
        self.assertEqual(reset["data_source"], "SIMULATED")
        self.assertEqual(len(reset["trucks"]), 7)

    def test_api_state_validation_and_consistent_error_envelope(self) -> None:
        state = self.client.get("/api/initial").json()

        # Partial state (trucks without docks) returns 400 with ok=False and message/detail
        partial = self.client.post("/api/state/evaluate", json={"trucks": state["trucks"]})
        self.assertEqual(partial.status_code, 400)
        partial_body = partial.json()
        self.assertFalse(partial_body["ok"])
        self.assertIn("provided together", partial_body["detail"])
        self.assertEqual(partial_body["message"], partial_body["detail"])

        # Corrupted referential state rejected with 400
        bad_docks = [*state["docks"]]
        bad_docks[0] = {**bad_docks[0], "assigned_truck": "TRK-GHOST"}
        corrupt = self.client.post("/api/auto-assign", json={"trucks": state["trucks"], "docks": bad_docks})
        self.assertEqual(corrupt.status_code, 400)
        self.assertFalse(corrupt.json()["ok"])

        # Blank dock_id rejected cleanly with 422
        blank_id = self.client.post(
            "/api/breakdown",
            json={"trucks": state["trucks"], "docks": state["docks"], "dock_id": "   "},
        )
        self.assertEqual(blank_id.status_code, 422)
        self.assertFalse(blank_id.json()["ok"])

        # Invalid service_mins rejected on /api/trucks
        bad_svc = self.client.post(
            "/api/trucks",
            json={
                "trucks": state["trucks"],
                "docks": state["docks"],
                "truck_id": "TRK-501",
                "carrier": "ZeroDuration",
                "trailer_type": "Dry Van",
                "cargo_type": "General Freight",
                "operation": "Inbound",
                "priority": "Standard",
                "eta": "10:00",
                "service_mins": 0,
            },
        )
        self.assertEqual(bad_svc.status_code, 200)
        self.assertFalse(bad_svc.json()["ok"])
        self.assertIn("service_mins", bad_svc.json()["message"])

    def test_csv_rejection_preserves_supplied_yard_state(self) -> None:
        state = self.client.get("/api/initial").json()
        # Add a custom truck first
        added = self.client.post(
            "/api/trucks",
            json={
                "trucks": state["trucks"],
                "docks": state["docks"],
                "truck_id": "TRK-KEEP",
                "carrier": "KeepMe Haul",
                "trailer_type": "Dry Van",
                "cargo_type": "General Freight",
                "operation": "Inbound",
                "priority": "Urgent",
                "eta": "07:50",
                "service_mins": 30,
            },
        ).json()
        self.assertTrue(added["ok"])

        # Upload invalid CSV WITH active state -> active state must remain unchanged
        rejected = self.client.post(
            "/api/csv",
            json={
                "csv_text": "truck_id,carrier\nBAD-1,Broken\n",
                "filename": "bad.csv",
                "trucks": added["trucks"],
                "docks": added["docks"],
            },
        ).json()
        self.assertFalse(rejected["ok"])
        self.assertEqual(len(rejected["trucks"]), 8)
        self.assertTrue(any(t["truck_id"] == "TRK-KEEP" for t in rejected["trucks"]))

        # Upload valid CSV WITH active docks -> clears Occupied docks while preserving Maintenance dock D-05
        accepted = self.client.post(
            "/api/csv",
            json={
                "csv_text": SAMPLE_CSV_TEMPLATE,
                "filename": "shift.csv",
                "trucks": added["trucks"],
                "docks": added["docks"],
            },
        ).json()
        self.assertTrue(accepted["ok"])
        self.assertEqual(len(accepted["trucks"]), 5)
        self.assertEqual(next(d for d in accepted["docks"] if d["dock_id"] == "D-05")["status"], "Maintenance")
        self.assertEqual(next(d for d in accepted["docks"] if d["dock_id"] == "D-01")["status"], "Available")

    def test_check_compatibility_and_complete_demonstration_workflow(self) -> None:
        # 1. Initial yard overview
        init = self.client.get("/api/initial").json()
        self.assertEqual(init["kpis"]["available_docks"], 3)
        self.assertEqual(init["kpis"]["occupied_docks"], 2)
        self.assertEqual(init["kpis"]["waiting_trucks"], 4)

        # 2. Add a truck
        added = self.client.post(
            "/api/trucks",
            json={
                "trucks": init["trucks"],
                "docks": init["docks"],
                "truck_id": "TRK-DEMO",
                "carrier": "Demo Logistics",
                "trailer_type": "Dry Van",
                "cargo_type": "General Freight",
                "operation": "Inbound",
                "priority": "Standard",
                "eta": "09:20",
                "service_mins": 35,
            },
        ).json()
        self.assertTrue(added["ok"])
        self.assertEqual(added["kpis"]["waiting_trucks"], 5)

        # 3. Allocate an Urgent truck (TRK-103 at 08:40 -> D-06)
        urgent_alloc = self.client.post(
            "/api/auto-assign",
            json={"trucks": added["trucks"], "docks": added["docks"]},
        ).json()
        self.assertTrue(urgent_alloc["ok"])
        self.assertIn("TRK-103", urgent_alloc["message"])
        self.assertEqual(urgent_alloc["kpis"]["occupied_docks"], 3)
        self.assertEqual(urgent_alloc["kpis"]["available_docks"], 2)

        # 4. Attempt an incompatible assignment (TRK-105 Reefer/Cold Chain -> D-02 Dry Van/General Freight)
        compat = self.client.post(
            "/api/check-compatibility",
            json={
                "trucks": urgent_alloc["trucks"],
                "docks": urgent_alloc["docks"],
                "truck_id": "TRK-105",
                "dock_id": "D-02",
            },
        ).json()
        self.assertFalse(compat["compatible"])
        incompat = self.client.post(
            "/api/allocate",
            json={
                "trucks": urgent_alloc["trucks"],
                "docks": urgent_alloc["docks"],
                "truck_id": "TRK-105",
                "dock_id": "D-02",
            },
        ).json()
        self.assertFalse(incompat["ok"])
        self.assertEqual(incompat["kpis"]["occupied_docks"], 3)

        # 5. Simulate a dock breakdown on D-01 (displaces TRK-101 and auto-reschedules)
        brk = self.client.post(
            "/api/breakdown",
            json={"trucks": incompat["trucks"], "docks": incompat["docks"], "dock_id": "D-01"},
        ).json()
        self.assertTrue(brk["ok"])
        self.assertEqual(brk["kpis"]["breakdown_docks"], 1)
        self.assertEqual(brk["kpis"]["offline_docks"], 2)
        trk101 = next(t for t in brk["trucks"] if t["truck_id"] == "TRK-101")
        self.assertEqual(trk101["status"], "Docked")

        # 6. Recover broken dock D-01
        restored = self.client.post(
            "/api/restore",
            json={"trucks": brk["trucks"], "docks": brk["docks"], "dock_id": "D-01"},
        ).json()
        self.assertTrue(restored["ok"])
        self.assertEqual(restored["kpis"]["breakdown_docks"], 0)
        self.assertEqual(restored["kpis"]["offline_docks"], 1)

        # 7. Complete service on TRK-101's new dock
        trk101_dock = next(t for t in restored["trucks"] if t["truck_id"] == "TRK-101")["assigned_dock"]
        completed = self.client.post(
            "/api/release",
            json={
                "trucks": restored["trucks"],
                "docks": restored["docks"],
                "dock_id": trk101_dock,
                "mark_completed": True,
            },
        ).json()
        self.assertTrue(completed["ok"])
        self.assertEqual(next(t for t in completed["trucks"] if t["truck_id"] == "TRK-101")["status"], "Completed")
        self.assertEqual(completed["kpis"]["completed_trucks"], 2)

        # 8. Import a valid CSV
        csv_valid = self.client.post(
            "/api/csv",
            json={
                "csv_text": SAMPLE_CSV_TEMPLATE,
                "filename": "demo.csv",
                "trucks": completed["trucks"],
                "docks": completed["docks"],
            },
        ).json()
        self.assertTrue(csv_valid["ok"])
        self.assertEqual(csv_valid["data_source"], "USER CSV")
        self.assertEqual(csv_valid["kpis"]["waiting_trucks"], 5)

        # 9. Reject an invalid CSV without changing yard state
        csv_invalid = self.client.post(
            "/api/csv",
            json={
                "csv_text": "truck_id,carrier,trailer_type,operation,priority,eta\nBAD,Co,Rocket,Inbound,Urgent,99:99\n",
                "filename": "bad.csv",
                "trucks": csv_valid["trucks"],
                "docks": csv_valid["docks"],
            },
        ).json()
        self.assertFalse(csv_invalid["ok"])
        self.assertEqual([t["truck_id"] for t in csv_invalid["trucks"]], [t["truck_id"] for t in csv_valid["trucks"]])

        # 10. Reset the yard -> repeatable initial state
        reset = self.client.post("/api/reset").json()
        self.assertTrue(reset["ok"])
        self.assertEqual(reset["data_source"], "SIMULATED")
        self.assertEqual(reset["kpis"], init["kpis"])

    def test_security_headers_cors_and_payload_limits(self) -> None:
        res_health = self.client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(res_health.status_code, 200)
        self.assertEqual(res_health.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(res_health.headers.get("x-frame-options"), "DENY")
        self.assertEqual(res_health.headers.get("referrer-policy"), "strict-origin-when-cross-origin")
        self.assertIn("no-store", res_health.headers.get("cache-control", ""))
        self.assertEqual(res_health.headers.get("access-control-allow-origin"), "http://localhost:5173")

        # Untrusted origin must not be reflected in ACAO
        res_evil = self.client.get("/api/health", headers={"Origin": "https://evil.example"})
        self.assertIsNone(res_evil.headers.get("access-control-allow-origin"))

        # Oversized body (> 1 MB) rejected with 413
        oversized = self.client.post(
            "/api/csv",
            content='{"csv_text":"' + ("A" * (1024 * 1024 + 100)) + '"}',
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(oversized.status_code, 413)
        self.assertFalse(oversized.json()["ok"])

        # Path-traversal filename sanitized in /api/csv
        csv_trav = self.client.post(
            "/api/csv",
            json={"csv_text": SAMPLE_CSV_TEMPLATE, "filename": "../../secret/shift.csv"},
        ).json()
        self.assertTrue(csv_trav["ok"])
        self.assertEqual(csv_trav["source_detail"], "shift.csv")


if __name__ == "__main__":
    unittest.main()
