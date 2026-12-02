"""Core database and parking business logic for Parking Slot Desk."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta
import os
import re
import sqlite3
from typing import Any, Iterator

VEHICLE_RATES: dict[str, int] = {
    "two_wheeler": 10,
    "car": 20,
}

VEHICLE_LABELS: dict[str, str] = {
    "two_wheeler": "Two-Wheeler",
    "car": "Car",
}

DEFAULT_SLOTS: tuple[str, ...] = ("A-1", "A-2", "A-3", "A-4", "A-5")


class ParkingError(Exception):
    """Domain validation or state error suitable for displaying to the user."""


def _parse_dt(value: datetime | str) -> datetime:
    """Parse an ISO datetime string or return a datetime object."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value.strip())
    raise ValueError("Invalid datetime value.")


def _format_dt(value: datetime | str | None) -> str:
    """Format a datetime (or current local time) as an ISO-8601 string."""
    dt = datetime.now() if value is None else _parse_dt(value)
    return dt.isoformat(sep=" ", timespec="seconds")


def normalize_vehicle_no(vehicle_no: str) -> str:
    """Normalize vehicle registration number for consistent duplicate checks."""
    cleaned = re.sub(r"\s+", " ", (vehicle_no or "").strip().upper())
    if not cleaned:
        raise ParkingError("Vehicle number is required.")
    if len(cleaned) > 20:
        raise ParkingError("Vehicle number must be 20 characters or fewer.")
    if not re.fullmatch(r"[A-Z0-9 -]+", cleaned) or not re.search(r"[A-Z0-9]{2}", cleaned):
        raise ParkingError(
            "Enter a valid vehicle number using letters, numbers, spaces, or hyphens."
        )
    return cleaned


def validate_owner(owner: str) -> str:
    """Validate and clean the vehicle owner's name."""
    cleaned = re.sub(r"\s+", " ", (owner or "").strip())
    if not cleaned:
        raise ParkingError("Owner name is required.")
    if len(cleaned) > 60:
        raise ParkingError("Owner name must be 60 characters or fewer.")
    return cleaned


def validate_slot_label(label: str) -> str:
    """Validate and clean a parking slot label."""
    cleaned = re.sub(r"\s+", " ", (label or "").strip())
    if not cleaned:
        raise ParkingError("Slot label is required.")
    if len(cleaned) > 20:
        raise ParkingError("Slot label must be 20 characters or fewer.")
    return cleaned


def calculate_billed_hours(in_time: datetime | str, out_time: datetime | str) -> int:
    """Calculate billable hours by rounding any partial hour up (minimum 1 hour)."""
    in_dt = _parse_dt(in_time)
    out_dt = _parse_dt(out_time)
    if out_dt < in_dt:
        raise ValueError("Exit time cannot be earlier than entry time.")

    delta = out_dt - in_dt
    total_seconds = delta.days * 86400 + delta.seconds
    if delta.microseconds > 0:
        total_seconds += 1

    if total_seconds == 0:
        return 1
    return (total_seconds + 3599) // 3600


def calculate_fee(
    in_time: datetime | str,
    out_time: datetime | str,
    vehicle_type: str = "two_wheeler",
) -> int:
    """Calculate parking fee: billed hours rounded up * vehicle hourly rate."""
    rate = VEHICLE_RATES.get(vehicle_type)
    if rate is None:
        raise ValueError(f"Unsupported vehicle type: {vehicle_type}")
    hours = calculate_billed_hours(in_time, out_time)
    return hours * rate


@contextmanager
def get_connection(db_path: str) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection with row access and foreign keys enabled."""
    conn = sqlite3.connect(db_path, timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: str, seed_defaults: bool = True) -> None:
    """Create tables and indexes if missing; optionally seed starter slots on first run."""
    db_is_new = not os.path.exists(db_path) or os.path.getsize(db_path) == 0

    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS slots (
                slot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                label TEXT NOT NULL UNIQUE,
                occupied INTEGER NOT NULL DEFAULT 0 CHECK (occupied IN (0, 1))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS parkings (
                park_id INTEGER PRIMARY KEY AUTOINCREMENT,
                slot_id INTEGER NOT NULL,
                vehicle_no TEXT NOT NULL,
                owner TEXT NOT NULL,
                vehicle_type TEXT NOT NULL DEFAULT 'two_wheeler'
                    CHECK (vehicle_type IN ('two_wheeler', 'car')),
                in_time TEXT NOT NULL,
                out_time TEXT,
                fee INTEGER,
                FOREIGN KEY (slot_id) REFERENCES slots(slot_id)
            )
            """
        )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_vehicle
                ON parkings(vehicle_no)
                WHERE out_time IS NULL
            """
        )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_slot
                ON parkings(slot_id)
                WHERE out_time IS NULL
            """
        )

        if seed_defaults and db_is_new:
            for label in DEFAULT_SLOTS:
                conn.execute(
                    "INSERT OR IGNORE INTO slots (label, occupied) VALUES (?, 0)",
                    (label,),
                )
        conn.commit()


def add_slot(db_path: str, label: str) -> dict[str, Any]:
    """Add a new parking slot with a unique label."""
    cleaned_label = validate_slot_label(label)
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT slot_id FROM slots WHERE LOWER(label) = LOWER(?)",
            (cleaned_label,),
        ).fetchone()
        if existing is not None:
            conn.rollback()
            raise ParkingError(f"Slot '{cleaned_label}' already exists.")

        cur = conn.execute(
            "INSERT INTO slots (label, occupied) VALUES (?, 0)",
            (cleaned_label,),
        )
        conn.commit()
        return {"slot_id": cur.lastrowid, "label": cleaned_label, "occupied": 0}


def delete_slot(db_path: str, slot_id: int) -> str:
    """Delete a slot only if it is free and has zero parking history."""
    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        slot = conn.execute(
            "SELECT slot_id, label, occupied FROM slots WHERE slot_id = ?",
            (slot_id,),
        ).fetchone()
        if slot is None:
            conn.rollback()
            raise ParkingError("Selected slot does not exist.")

        if slot["occupied"] == 1:
            conn.rollback()
            raise ParkingError(
                f"Cannot delete slot '{slot['label']}' because a vehicle is currently parked there."
            )

        history = conn.execute(
            "SELECT COUNT(*) AS cnt FROM parkings WHERE slot_id = ?",
            (slot_id,),
        ).fetchone()
        if history["cnt"] > 0:
            conn.rollback()
            raise ParkingError(
                f"Cannot delete slot '{slot['label']}' because it has {history['cnt']} parking history record(s)."
            )

        conn.execute("DELETE FROM slots WHERE slot_id = ?", (slot_id,))
        conn.commit()
        return str(slot["label"])


def park_vehicle(
    db_path: str,
    vehicle_no: str,
    owner: str,
    vehicle_type: str = "two_wheeler",
    in_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Assign a free slot to a vehicle using one guarded UPDATE."""
    clean_vehicle = normalize_vehicle_no(vehicle_no)
    clean_owner = validate_owner(owner)
    if vehicle_type not in VEHICLE_RATES:
        raise ParkingError("Please choose a valid vehicle type (Two-Wheeler or Car).")

    in_time_str = _format_dt(in_time)

    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")

        active = conn.execute(
            """
            SELECT p.park_id, s.label AS slot_label
            FROM parkings p
            JOIN slots s ON p.slot_id = s.slot_id
            WHERE p.vehicle_no = ? AND p.out_time IS NULL
            """,
            (clean_vehicle,),
        ).fetchone()
        if active is not None:
            conn.rollback()
            raise ParkingError(
                f"Vehicle {clean_vehicle} is already parked in slot {active['slot_label']}."
            )

        free_slot = conn.execute(
            "SELECT slot_id, label FROM slots WHERE occupied = 0 ORDER BY slot_id ASC LIMIT 1"
        ).fetchone()
        if free_slot is None:
            conn.rollback()
            raise ParkingError("Parking lot is full! No free slots available.")

        # Guarded UPDATE: claims the slot only if it is still free (occupied = 0).
        updated = conn.execute(
            "UPDATE slots SET occupied = 1 WHERE slot_id = ? AND occupied = 0",
            (free_slot["slot_id"],),
        )
        if updated.rowcount != 1:
            conn.rollback()
            raise ParkingError("Slot could not be claimed because it is no longer free.")

        cur = conn.execute(
            """
            INSERT INTO parkings (slot_id, vehicle_no, owner, vehicle_type, in_time, out_time, fee)
            VALUES (?, ?, ?, ?, ?, NULL, NULL)
            """,
            (free_slot["slot_id"], clean_vehicle, clean_owner, vehicle_type, in_time_str),
        )
        conn.commit()
        return {
            "park_id": cur.lastrowid,
            "slot_id": free_slot["slot_id"],
            "slot_label": free_slot["label"],
            "vehicle_no": clean_vehicle,
            "owner": clean_owner,
            "vehicle_type": vehicle_type,
            "in_time": in_time_str,
        }


def exit_vehicle(
    db_path: str,
    park_id: int | None = None,
    vehicle_no: str | None = None,
    out_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Exit an active parked vehicle, free its slot, and compute the parking fee."""
    if park_id is None and not (vehicle_no and vehicle_no.strip()):
        raise ParkingError("Provide a vehicle to exit.")

    out_time_str = _format_dt(out_time)

    with get_connection(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")

        if park_id is not None:
            active = conn.execute(
                """
                SELECT p.*, s.label AS slot_label
                FROM parkings p
                JOIN slots s ON p.slot_id = s.slot_id
                WHERE p.park_id = ? AND p.out_time IS NULL
                """,
                (park_id,),
            ).fetchone()
        else:
            clean_vehicle = normalize_vehicle_no(vehicle_no or "")
            active = conn.execute(
                """
                SELECT p.*, s.label AS slot_label
                FROM parkings p
                JOIN slots s ON p.slot_id = s.slot_id
                WHERE p.vehicle_no = ? AND p.out_time IS NULL
                """,
                (clean_vehicle,),
            ).fetchone()

        if active is None:
            conn.rollback()
            raise ParkingError("No active parking record found for that vehicle.")

        try:
            billed_hours = calculate_billed_hours(active["in_time"], out_time_str)
            fee = calculate_fee(active["in_time"], out_time_str, active["vehicle_type"])
        except ValueError as exc:
            conn.rollback()
            raise ParkingError(str(exc)) from exc

        updated_parking = conn.execute(
            "UPDATE parkings SET out_time = ?, fee = ? WHERE park_id = ? AND out_time IS NULL",
            (out_time_str, fee, active["park_id"]),
        )
        if updated_parking.rowcount != 1:
            conn.rollback()
            raise ParkingError("This vehicle has already exited.")

        updated_slot = conn.execute(
            "UPDATE slots SET occupied = 0 WHERE slot_id = ? AND occupied = 1",
            (active["slot_id"],),
        )
        if updated_slot.rowcount != 1:
            conn.rollback()
            raise ParkingError("Slot state mismatch while freeing the slot.")

        conn.commit()
        return {
            "park_id": active["park_id"],
            "slot_id": active["slot_id"],
            "slot_label": active["slot_label"],
            "vehicle_no": active["vehicle_no"],
            "owner": active["owner"],
            "vehicle_type": active["vehicle_type"],
            "in_time": active["in_time"],
            "out_time": out_time_str,
            "billed_hours": billed_hours,
            "fee": fee,
        }


def list_active_parkings(db_path: str) -> list[dict[str, Any]]:
    """Return all currently parked vehicles ordered by most recent entry."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT p.park_id, p.slot_id, s.label AS slot_label,
                   p.vehicle_no, p.owner, p.vehicle_type, p.in_time
            FROM parkings p
            JOIN slots s ON p.slot_id = s.slot_id
            WHERE p.out_time IS NULL
            ORDER BY p.park_id DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def list_slots_for_manager(db_path: str) -> list[dict[str, Any]]:
    """Return all slots with current occupant info and total history count."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                s.slot_id,
                s.label,
                s.occupied,
                COUNT(p.park_id) AS history_count,
                MAX(CASE WHEN p.out_time IS NULL THEN p.vehicle_no END) AS current_vehicle,
                MAX(CASE WHEN p.out_time IS NULL THEN p.owner END) AS current_owner
            FROM slots s
            LEFT JOIN parkings p ON s.slot_id = p.slot_id
            GROUP BY s.slot_id, s.label, s.occupied
            ORDER BY s.slot_id ASC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def get_summary(db_path: str) -> dict[str, Any]:
    """Compute summary metrics directly via SQL COUNT, SUM, and AVG."""
    with get_connection(db_path) as conn:
        slot_stats = conn.execute(
            """
            SELECT
                COUNT(*) AS total_slots,
                COALESCE(SUM(CASE WHEN occupied = 0 THEN 1 ELSE 0 END), 0) AS free_slots,
                COALESCE(SUM(CASE WHEN occupied = 1 THEN 1 ELSE 0 END), 0) AS occupied_slots
            FROM slots
            """
        ).fetchone()

        parking_stats = conn.execute(
            """
            SELECT
                COUNT(*) AS total_parkings,
                COALESCE(SUM(CASE WHEN out_time IS NULL THEN 1 ELSE 0 END), 0) AS active_parkings,
                COALESCE(SUM(CASE WHEN out_time IS NOT NULL THEN 1 ELSE 0 END), 0) AS completed_parkings,
                COALESCE(SUM(fee), 0) AS total_fees,
                COALESCE(ROUND(AVG(fee), 2), 0) AS avg_fee
            FROM parkings
            """
        ).fetchone()

        by_vehicle_type = conn.execute(
            """
            SELECT
                vehicle_type,
                COUNT(*) AS total_trips,
                COALESCE(SUM(CASE WHEN out_time IS NULL THEN 1 ELSE 0 END), 0) AS active_count,
                COALESCE(SUM(CASE WHEN out_time IS NOT NULL THEN 1 ELSE 0 END), 0) AS completed_count,
                COALESCE(SUM(fee), 0) AS total_fees,
                COALESCE(ROUND(AVG(fee), 2), 0) AS avg_fee
            FROM parkings
            GROUP BY vehicle_type
            ORDER BY vehicle_type ASC
            """
        ).fetchall()

        by_day = conn.execute(
            """
            SELECT
                DATE(out_time) AS park_date,
                COUNT(*) AS completed_trips,
                COALESCE(SUM(fee), 0) AS total_profit,
                COALESCE(ROUND(AVG(fee), 2), 0) AS avg_fee
            FROM parkings
            WHERE out_time IS NOT NULL
            GROUP BY DATE(out_time)
            ORDER BY park_date DESC
            """
        ).fetchall()

        free_slot_labels = conn.execute(
            "SELECT label FROM slots WHERE occupied = 0 ORDER BY slot_id ASC"
        ).fetchall()

        recent_completed = conn.execute(
            """
            SELECT p.park_id, s.label AS slot_label, p.vehicle_no, p.owner,
                   p.vehicle_type, p.in_time, p.out_time, p.fee
            FROM parkings p
            JOIN slots s ON p.slot_id = s.slot_id
            WHERE p.out_time IS NOT NULL
            ORDER BY p.park_id DESC
            LIMIT 20
            """
        ).fetchall()

        return {
            "slots": dict(slot_stats),
            "parkings": dict(parking_stats),
            "by_vehicle_type": [dict(row) for row in by_vehicle_type],
            "by_day": [dict(row) for row in by_day],
            "free_slot_labels": [row["label"] for row in free_slot_labels],
            "recent_completed": [dict(row) for row in recent_completed],
        }


def simulate_active_exit(
    db_path: str,
    park_id: int,
    duration_minutes: int,
) -> dict[str, Any]:
    """Simulate a parked vehicle staying for duration_minutes and exiting."""
    if duration_minutes < 0:
        raise ParkingError("Simulated duration cannot be negative.")
    if duration_minutes > 525600:
        raise ParkingError("Simulated duration must be 1 year (525600 minutes) or less.")

    with get_connection(db_path) as conn:
        active = conn.execute(
            "SELECT in_time FROM parkings WHERE park_id = ? AND out_time IS NULL",
            (park_id,),
        ).fetchone()
        if active is None:
            raise ParkingError("Selected active parking entry was not found.")
        simulated_out = _parse_dt(active["in_time"]) + timedelta(minutes=duration_minutes)

    return exit_vehicle(db_path, park_id=park_id, out_time=simulated_out)


def simulate_full_trip(
    db_path: str,
    vehicle_no: str,
    owner: str,
    vehicle_type: str,
    duration_minutes: int,
    in_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Simulate parking a vehicle, staying for duration_minutes, and exiting."""
    if duration_minutes < 0:
        raise ParkingError("Simulated duration cannot be negative.")
    if duration_minutes > 525600:
        raise ParkingError("Simulated duration must be 1 year (525600 minutes) or less.")

    start_dt = datetime.now() if in_time is None else _parse_dt(in_time)
    parked = park_vehicle(
        db_path,
        vehicle_no=vehicle_no,
        owner=owner,
        vehicle_type=vehicle_type,
        in_time=start_dt,
    )
    end_dt = start_dt + timedelta(minutes=duration_minutes)
    return exit_vehicle(db_path, park_id=parked["park_id"], out_time=end_dt)
