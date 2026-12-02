"""Automated tests for Parking Slot Desk."""

from datetime import datetime, timedelta
import os
import tempfile
import unittest

from app import create_app
from parking import (
    ParkingError,
    add_slot,
    calculate_billed_hours,
    calculate_fee,
    delete_slot,
    exit_vehicle,
    get_summary,
    init_db,
    park_vehicle,
)


class ParkingLogicTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_parking.db")
        init_db(self.db_path, seed_defaults=False)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_fee_rounding_boundaries(self) -> None:
        start = datetime(2026, 12, 2, 10, 0, 0)

        self.assertEqual(calculate_billed_hours(start, start), 1)
        self.assertEqual(calculate_billed_hours(start, start + timedelta(minutes=60)), 1)
        self.assertEqual(calculate_billed_hours(start, start + timedelta(minutes=61)), 2)
        self.assertEqual(calculate_billed_hours(start, start + timedelta(minutes=120)), 2)
        self.assertEqual(calculate_billed_hours(start, start + timedelta(minutes=121)), 3)

        self.assertEqual(
            calculate_fee(start, start + timedelta(minutes=61), "two_wheeler"),
            20,
        )
        self.assertEqual(
            calculate_fee(start, start + timedelta(minutes=61), "car"),
            40,
        )

        with self.assertRaises(ValueError):
            calculate_fee(start, start - timedelta(minutes=1), "two_wheeler")

    def test_demo_full_lot_refusal_and_exit_fee(self) -> None:
        add_slot(self.db_path, "A-1")
        add_slot(self.db_path, "A-2")

        t0 = datetime(2026, 12, 2, 9, 0, 0)
        p1 = park_vehicle(self.db_path, "KA01AB1111", "Asha", "two_wheeler", in_time=t0)
        p2 = park_vehicle(self.db_path, "KA01AB2222", "Bala", "car", in_time=t0)

        self.assertEqual(p1["slot_label"], "A-1")
        self.assertEqual(p2["slot_label"], "A-2")

        with self.assertRaises(ParkingError) as ctx:
            park_vehicle(self.db_path, "KA01AB3333", "Charan", "car", in_time=t0)
        self.assertIn("full", str(ctx.exception).lower())

        receipt = exit_vehicle(
            self.db_path,
            park_id=p1["park_id"],
            out_time=t0 + timedelta(minutes=61),
        )
        self.assertEqual(receipt["billed_hours"], 2)
        self.assertEqual(receipt["fee"], 20)

        p3 = park_vehicle(self.db_path, "KA01AB3333", "Charan", "car", in_time=t0)
        self.assertEqual(p3["slot_label"], "A-1")

    def test_vehicle_cannot_park_twice_at_once(self) -> None:
        add_slot(self.db_path, "B-1")
        add_slot(self.db_path, "B-2")

        t0 = datetime(2026, 12, 2, 11, 0, 0)
        park_vehicle(self.db_path, "ka05mn9090", "Deepa", "two_wheeler", in_time=t0)

        with self.assertRaises(ParkingError) as ctx:
            park_vehicle(self.db_path, "KA05MN9090", "Deepa", "two_wheeler", in_time=t0)
        self.assertIn("already parked", str(ctx.exception).lower())

        exit_vehicle(self.db_path, vehicle_no="KA05MN9090", out_time=t0 + timedelta(minutes=30))
        repark = park_vehicle(self.db_path, "KA05MN9090", "Deepa", "two_wheeler", in_time=t0)
        self.assertEqual(repark["slot_label"], "B-1")

    def test_delete_slot_history_and_occupied_guards(self) -> None:
        s1 = add_slot(self.db_path, "S-1")
        s2 = add_slot(self.db_path, "S-2")

        self.assertEqual(delete_slot(self.db_path, s2["slot_id"]), "S-2")

        t0 = datetime(2026, 12, 2, 12, 0, 0)
        p = park_vehicle(self.db_path, "TN09XY4321", "Eshan", "car", in_time=t0)

        with self.assertRaises(ParkingError):
            delete_slot(self.db_path, s1["slot_id"])

        exit_vehicle(self.db_path, park_id=p["park_id"], out_time=t0 + timedelta(minutes=61))

        with self.assertRaises(ParkingError) as ctx:
            delete_slot(self.db_path, s1["slot_id"])
        self.assertIn("history", str(ctx.exception).lower())

    def test_sql_summary_counts_sum_avg(self) -> None:
        add_slot(self.db_path, "C-1")
        add_slot(self.db_path, "C-2")

        t0 = datetime(2026, 12, 2, 8, 0, 0)
        p1 = park_vehicle(self.db_path, "MH12AA1000", "Farah", "two_wheeler", in_time=t0)
        exit_vehicle(self.db_path, park_id=p1["park_id"], out_time=t0 + timedelta(minutes=61))

        p2 = park_vehicle(self.db_path, "MH12BB2000", "Gopal", "car", in_time=t0)
        exit_vehicle(self.db_path, park_id=p2["park_id"], out_time=t0 + timedelta(minutes=45))

        park_vehicle(self.db_path, "MH12CC3000", "Hema", "two_wheeler", in_time=t0)

        summary = get_summary(self.db_path)
        self.assertEqual(summary["slots"]["total_slots"], 2)
        self.assertEqual(summary["slots"]["free_slots"], 1)
        self.assertEqual(summary["slots"]["occupied_slots"], 1)
        self.assertEqual(summary["parkings"]["completed_parkings"], 2)
        self.assertEqual(summary["parkings"]["active_parkings"], 1)
        self.assertEqual(summary["parkings"]["total_fees"], 40)
        self.assertEqual(summary["parkings"]["avg_fee"], 20.0)


class FlaskRouteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "web_parking.db")
        self.app = create_app(db_path=self.db_path, seed_defaults=True)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_pages_and_friendly_bad_input_handling(self) -> None:
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/manager").status_code, 200)
        self.assertEqual(self.client.get("/summary").status_code, 200)

        resp = self.client.post(
            "/user/park",
            data={"vehicle_no": "   ", "owner": "", "vehicle_type": "car"},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Vehicle number is required.", resp.data)

        resp = self.client.post(
            "/user/exit",
            data={"park_id": "not-an-int"},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"Invalid parking entry selected.", resp.data)

        resp = self.client.post(
            "/manager/slots/add",
            data={"label": "A-1"},
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"already exists", resp.data)

        resp = self.client.get("/nonexistent-page", follow_redirects=True)
        self.assertEqual(resp.status_code, 200)

    def test_end_to_end_web_flow(self) -> None:
        for idx in range(1, 6):
            resp = self.client.post(
                "/user/park",
                data={
                    "vehicle_no": f"KA01XX000{idx}",
                    "owner": f"Student {idx}",
                    "vehicle_type": "two_wheeler",
                },
                follow_redirects=True,
            )
            self.assertEqual(resp.status_code, 200)
            self.assertIn(f"KA01XX000{idx}".encode(), resp.data)

        refusal = self.client.post(
            "/user/park",
            data={"vehicle_no": "KA01XX0006", "owner": "Student 6", "vehicle_type": "car"},
            follow_redirects=True,
        )
        self.assertIn(b"Parking lot is full", refusal.data)

        exit_resp = self.client.post(
            "/user/exit",
            data={"vehicle_no": "KA01XX0001"},
            follow_redirects=True,
        )
        self.assertIn(b"Exit Fee Receipt", exit_resp.data)
        self.assertIn(b"Rs 10", exit_resp.data)

        summary_resp = self.client.get("/summary")
        self.assertIn(b"Rs 10", summary_resp.data)

    def test_simulation_and_daily_profits(self) -> None:
        self.assertEqual(self.client.get("/simulation").status_code, 200)

        # Simulate a full 61-minute two-wheeler trip on 2026-12-01 (2 hrs -> Rs 20)
        sim1 = self.client.post(
            "/simulation/trip",
            data={
                "vehicle_no": "KA01SIM01",
                "owner": "Sim One",
                "vehicle_type": "two_wheeler",
                "duration_minutes": "61",
                "park_date": "2026-12-01",
            },
            follow_redirects=True,
        )
        self.assertEqual(sim1.status_code, 200)
        self.assertIn(b"Simulation Result", sim1.data)
        self.assertIn(b"Rs 20", sim1.data)

        # Park a car normally, then simulate its exit after 61 minutes (2 hrs -> Rs 40)
        self.client.post(
            "/user/park",
            data={"vehicle_no": "KA01SIM02", "owner": "Sim Two", "vehicle_type": "car"},
            follow_redirects=True,
        )
        sim2 = self.client.post(
            "/simulation/exit",
            data={"park_id": "2", "duration_minutes": "61"},
            follow_redirects=True,
        )
        self.assertEqual(sim2.status_code, 200)
        self.assertIn(b"Rs 40", sim2.data)

        # Bad simulation input should not crash
        bad = self.client.post(
            "/simulation/trip",
            data={
                "vehicle_no": "KA01SIM03",
                "owner": "Sim Three",
                "vehicle_type": "car",
                "duration_minutes": "-5",
            },
            follow_redirects=True,
        )
        self.assertEqual(bad.status_code, 200)
        self.assertIn(b"cannot be negative", bad.data)

        summary = self.client.get("/summary")
        self.assertIn(b"Total Profits Earned Per Day", summary.data)
        self.assertIn(b"2026-12-01", summary.data)
        self.assertIn(b"Rs 60", summary.data)


if __name__ == "__main__":
    unittest.main()
