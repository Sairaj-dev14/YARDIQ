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


if __name__ == "__main__":
    unittest.main()
