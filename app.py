"""Flask web application for Parking Slot Desk."""

from __future__ import annotations

import os
import sqlite3
from flask import Flask, flash, redirect, render_template, request, session, url_for

from parking import (
    ParkingError,
    VEHICLE_LABELS,
    VEHICLE_RATES,
    add_slot,
    delete_slot,
    exit_vehicle,
    get_summary,
    init_db,
    list_active_parkings,
    list_slots_for_manager,
    park_vehicle,
    simulate_active_exit,
    simulate_full_trip,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "parking.db")


def create_app(db_path: str | None = None, seed_defaults: bool = True) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY", "parking-slot-desk-secret-key")

    resolved_db = db_path or os.environ.get("PARKING_DB_PATH") or DEFAULT_DB_PATH
    app.config["DB_PATH"] = resolved_db
    init_db(resolved_db, seed_defaults=seed_defaults)

    @app.context_processor
    def inject_constants() -> dict[str, object]:
        return {
            "vehicle_rates": VEHICLE_RATES,
            "vehicle_labels": VEHICLE_LABELS,
        }

    def _render_dashboard(active_page: str = "user"):
        db = app.config["DB_PATH"]
        active_parkings = list_active_parkings(db)
        slots = list_slots_for_manager(db)
        free_slots = [s for s in slots if s["occupied"] == 0]
        occupied_slots = [s for s in slots if s["occupied"] == 1]
        summary = get_summary(db)
        last_receipt = session.pop("last_receipt", None)
        sim_receipt = session.pop("sim_receipt", None)
        return render_template(
            "index.html",
            active_page=active_page,
            active_parkings=active_parkings,
            slots=slots,
            free_slots=free_slots,
            occupied_slots=occupied_slots,
            free_count=summary["slots"]["free_slots"],
            total_slots=summary["slots"]["total_slots"],
            summary=summary,
            last_receipt=last_receipt,
            sim_receipt=sim_receipt,
        )

    @app.route("/")
    @app.route("/user")
    def user_desk():
        return _render_dashboard("user")

    @app.route("/user/park", methods=["POST"])
    def user_park():
        db = app.config["DB_PATH"]
        vehicle_no = request.form.get("vehicle_no", "")
        owner = request.form.get("owner", "")
        vehicle_type = request.form.get("vehicle_type", "two_wheeler")

        try:
            result = park_vehicle(
                db,
                vehicle_no=vehicle_no,
                owner=owner,
                vehicle_type=vehicle_type,
            )
            flash(
                f"Parked {result['vehicle_no']} ({result['owner']}) in slot {result['slot_label']}.",
                "success",
            )
        except ParkingError as exc:
            flash(str(exc), "error")
        except sqlite3.Error:
            flash("Could not park vehicle due to a database rule conflict. Please try again.", "error")

        return redirect(url_for("user_desk"))

    @app.route("/user/exit", methods=["POST"])
    def user_exit():
        db = app.config["DB_PATH"]
        raw_park_id = request.form.get("park_id", "").strip()
        vehicle_no = request.form.get("vehicle_no", "").strip()

        park_id: int | None = None
        if raw_park_id:
            try:
                park_id = int(raw_park_id)
            except ValueError:
                flash("Invalid parking entry selected.", "error")
                return redirect(url_for("user_desk"))

        try:
            receipt = exit_vehicle(
                db,
                park_id=park_id,
                vehicle_no=vehicle_no or None,
            )
            session["last_receipt"] = receipt
            flash(
                f"Exited {receipt['vehicle_no']} from slot {receipt['slot_label']}. "
                f"Billed {receipt['billed_hours']} hour(s): Rs {receipt['fee']}.",
                "success",
            )
        except ParkingError as exc:
            flash(str(exc), "error")
        except sqlite3.Error:
            flash("Could not complete vehicle exit. Please try again.", "error")

        return redirect(url_for("user_desk"))

    @app.route("/manager")
    def manager_desk():
        return _render_dashboard("manager")

    @app.route("/manager/slots/add", methods=["POST"])
    def manager_add_slot():
        db = app.config["DB_PATH"]
        label = request.form.get("label", "")
        try:
            created = add_slot(db, label)
            flash(f"Added slot '{created['label']}'.", "success")
        except ParkingError as exc:
            flash(str(exc), "error")
        except sqlite3.Error:
            flash("Could not add slot because that label may already exist.", "error")

        return redirect(url_for("manager_desk"))

    @app.route("/manager/slots/delete", methods=["POST"])
    def manager_delete_slot():
        db = app.config["DB_PATH"]
        raw_slot_id = request.form.get("slot_id", "").strip()
        try:
            slot_id = int(raw_slot_id)
        except ValueError:
            flash("Invalid slot selected for deletion.", "error")
            return redirect(url_for("manager_desk"))

        try:
            deleted_label = delete_slot(db, slot_id)
            flash(f"Deleted slot '{deleted_label}'.", "success")
        except ParkingError as exc:
            flash(str(exc), "error")
        except sqlite3.Error:
            flash("Could not delete slot due to existing references.", "error")

        return redirect(url_for("manager_desk"))

    @app.route("/summary")
    def summary_page():
        return _render_dashboard("summary")

    @app.route("/simulation")
    def simulation_page():
        return _render_dashboard("simulation")

    @app.route("/simulation/exit", methods=["POST"])
    def simulation_exit():
        db = app.config["DB_PATH"]
        raw_park_id = request.form.get("park_id", "").strip()
        raw_minutes = request.form.get("duration_minutes", "").strip()

        try:
            park_id = int(raw_park_id)
            duration_minutes = int(raw_minutes)
        except ValueError:
            flash("Please choose a parked vehicle and enter whole minutes (e.g. 61).", "error")
            return redirect(url_for("simulation_page"))

        try:
            receipt = simulate_active_exit(db, park_id=park_id, duration_minutes=duration_minutes)
            receipt["simulated_minutes"] = duration_minutes
            session["sim_receipt"] = receipt
            flash(
                f"Simulated {duration_minutes} min for {receipt['vehicle_no']} "
                f"(slot {receipt['slot_label']}): billed {receipt['billed_hours']} hr(s) = Rs {receipt['fee']}.",
                "success",
            )
        except ParkingError as exc:
            flash(str(exc), "error")
        except sqlite3.Error:
            flash("Could not run exit simulation. Please try again.", "error")

        return redirect(url_for("simulation_page"))

    @app.route("/simulation/trip", methods=["POST"])
    def simulation_trip():
        db = app.config["DB_PATH"]
        vehicle_no = request.form.get("vehicle_no", "")
        owner = request.form.get("owner", "")
        vehicle_type = request.form.get("vehicle_type", "two_wheeler")
        raw_minutes = request.form.get("duration_minutes", "").strip()
        raw_date = request.form.get("park_date", "").strip()

        try:
            duration_minutes = int(raw_minutes)
        except ValueError:
            flash("Please enter whole minutes for duration (e.g. 61).", "error")
            return redirect(url_for("simulation_page"))

        in_time = None
        if raw_date:
            try:
                in_time = f"{raw_date} 10:00:00"
            except ValueError:
                flash("Invalid date format.", "error")
                return redirect(url_for("simulation_page"))

        try:
            receipt = simulate_full_trip(
                db,
                vehicle_no=vehicle_no,
                owner=owner,
                vehicle_type=vehicle_type,
                duration_minutes=duration_minutes,
                in_time=in_time,
            )
            receipt["simulated_minutes"] = duration_minutes
            session["sim_receipt"] = receipt
            flash(
                f"Simulated full trip ({duration_minutes} min) for {receipt['vehicle_no']} "
                f"in slot {receipt['slot_label']}: billed {receipt['billed_hours']} hr(s) = Rs {receipt['fee']}.",
                "success",
            )
        except (ParkingError, ValueError) as exc:
            flash(str(exc), "error")
        except sqlite3.Error:
            flash("Could not run trip simulation. Please try again.", "error")

        return redirect(url_for("simulation_page"))

    @app.errorhandler(404)
    def handle_not_found(_error):
        flash("That page was not found. Redirected to User Desk.", "error")
        return redirect(url_for("user_desk"))

    @app.errorhandler(405)
    def handle_method_not_allowed(_error):
        flash("Unsupported request method. Please use the buttons on the page.", "error")
        return redirect(url_for("user_desk"))

    @app.errorhandler(500)
    def handle_server_error(_error):
        flash("Something went wrong while handling your request. Please try again.", "error")
        return redirect(url_for("user_desk"))

    return app


app = create_app()


def run_server() -> None:
    """Start the Flask development server."""
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=port, debug=debug)


if __name__ == "__main__":
    run_server()
