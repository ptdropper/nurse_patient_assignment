"""Flask interface for configuring nurses and viewing patient assignments."""

import io
import json
import os
import re

from flask import (
    Flask, redirect, render_template, request, send_file, send_from_directory,
    url_for,
)
from scheduler.paths import NURSES_FILE, PATIENTS_FILE, STATIC_DIR, TEMPLATE_DIR
from scheduler.solver import load_data
from scheduler.scheduler import (
    ScheduleInfeasibleError,
    ScheduleSolverError,
    assign_nurses_to_patients,
    diagnose_schedule_constraints,
)
from scheduler.continuity import (
    ContinuityCsvError, assignments_to_csv, parse_continuity_csv,
)
from scheduler.utils import save_schedule, get_static_version

app = Flask(
    __name__,
    static_folder=str(STATIC_DIR),
    template_folder=str(TEMPLATE_DIR),
)


def load_nurses():
    """Load nurse records or return a default record when none are available.

    Returns:
        list[dict]: Nurse records, or one default nurse record.

    Raises:
        OSError: If the nurse file exists but cannot be opened.
        json.JSONDecodeError: If the nurse file does not contain valid JSON.
    """
    if NURSES_FILE.exists():
        with NURSES_FILE.open("r", encoding="utf-8") as f:
            nurses = json.load(f)
        if nurses:
            return nurses
    return [{"id": 1, "name": "Nurse 1", "max_capacity": 0}]


def save_nurses(nurses):
    """Write nurse records to the configured nurses JSON file.

    Args:
        nurses: JSON-serializable nurse records.

    Raises:
        OSError: If the nurse file cannot be written.
        TypeError: If ``nurses`` is not JSON-serializable.
    """
    with NURSES_FILE.open("w", encoding="utf-8") as f:
        json.dump(nurses, f, indent=2)


def normalize_nurses(nurses, count):
    """Return nurse records for IDs from one through ``count``.

    Existing names and capacities are preserved when possible; missing records
    receive default names and zero capacity.

    Args:
        nurses: Existing nurse records.
        count: Number of nurse records to return.

    Returns:
        list[dict]: Normalized nurse records in ID order.
    """
    existing = {int(n.get("id", idx + 1)): n for idx, n in enumerate(nurses)}
    normalized = []
    for i in range(1, count + 1):
        current = existing.get(i, {})
        normalized.append({
            "id": i,
            "name": current.get("name") or f"Nurse {i}",
            "max_capacity": int(current.get("max_capacity", 0) or 0),
        })
    return normalized


@app.route("/nurse_capacity", methods=["POST"])
def nurse_capacity():
    """Update configured nurse names and capacities, then redirect to the index."""
    try:
        nurse_count = int(request.form.get("nurse_count", 6))
    except (TypeError, ValueError):
        nurse_count = 6
    nurse_count = max(1, min(20, nurse_count))

    nurses = normalize_nurses(load_nurses(), nurse_count)
    for i in range(1, nurse_count + 1):
        name = request.form.get(f"nurse_name_{i}", f"Nurse {i}")
        try:
            max_capacity = int(request.form.get(f"nurse_capacity_{i}", 0))
        except (ValueError, TypeError):
            max_capacity = 0
        nurses[i - 1]["name"] = name
        nurses[i - 1]["max_capacity"] = max_capacity
    save_nurses(nurses)
    return redirect(url_for("index"))


@app.route("/static/<path:path>")
def serve_static(path):
    """Serve a file from the static directory.

    Args:
        path: Path relative to the static directory.

    Returns:
        A Flask response containing the requested static file.
    """
    try:
        return send_from_directory(STATIC_DIR, path)
    except FileNotFoundError:
        return "File not found", 404


@app.route("/favicon.ico")
def serve_favicon():
    """Serve the favicon, or return an empty response if it is unavailable."""
    try:
        return send_from_directory(STATIC_DIR, "favicon.ico")
    except FileNotFoundError:
        return "", 204


@app.route("/", methods=["GET", "POST"])
def index():
    """Display the assignment page and process submitted scheduling changes.

    GET requests display the current patient data. POST requests update patient
    complexity and room-distance values, persist the patient data, and attempt
    to generate a schedule.

    Returns:
        A Flask response containing the rendered assignment page.
    """
    version = get_static_version()

    nurses, patients, history = load_data()
    nurse_count = len(nurses) if nurses else 6
    schedule = []
    error = None
    warnings = []
    continuity_preview = None
    has_continuity_locks = False
    diagnostics = []

    if request.method == "POST":
        try:
            max_row_difference = int(request.form.get("max_row_diff", 1))
        except ValueError:
            max_row_difference = 20
    else:
        max_row_difference = 99

    if request.method == "POST":
        for patient in patients:
            complexity = request.form.get(f"complexity_{patient['id']}")
            if complexity:
                try:
                    patient["complexity"] = int(complexity)
                except ValueError:
                    error = (
                        f"Complexity for patient {patient['id']} "
                        "must be a whole number."
                    )
            room_distance_max = request.form.get(f"room_distance_max_{patient['id']}")
            if room_distance_max is not None:
                patient["room_distance_max"] = int(room_distance_max)
        save_schedule(patients, filename=PATIENTS_FILE)

        uploaded_file = request.files.get("continuity_file")
        action = request.form.get("action", "generate")
        has_uploaded_file = bool(uploaded_file and uploaded_file.filename)

        if action == "reset_continuity":
            warnings.append(
                "Continuity locks were cleared. A fresh schedule was generated without CSV constraints."
            )
        if error is None and action != "reset_continuity" and (
            action == "preview_continuity" or has_uploaded_file
        ):
            if not has_uploaded_file:
                error = "Choose a continuity CSV file to preview."
            else:
                try:
                    csv_text = uploaded_file.read().decode("utf-8-sig")
                    locked_assignments, warnings = parse_continuity_csv(
                        csv_text, nurses, patients
                    )
                    patients_by_id = {
                        int(patient["id"]): patient for patient in patients
                    }
                    nurses_by_id = {
                        int(nurse["id"]): nurse for nurse in nurses
                    }
                    continuity_preview = [
                        {
                            "patient_id": patient_id,
                            "patient_name": patients_by_id[patient_id].get(
                                "name", str(patient_id)
                            ),
                            "nurse_id": nurse_id,
                            "nurse_name": nurses_by_id[nurse_id].get(
                                "name", str(nurse_id)
                            ),
                        }
                        for patient_id, nurse_id in locked_assignments.items()
                    ]
                except UnicodeDecodeError:
                    error = "The uploaded file must be a UTF-8 encoded CSV."
                except ContinuityCsvError as exc:
                    error = str(exc)
        elif error is None:
            try:
                locked_assignments = {}
                for key, value in request.form.items():
                    match = re.fullmatch(r"locked_assignment_(\d+)", key)
                    if match:
                        locked_assignments[int(match.group(1))] = int(value)
                has_continuity_locks = bool(locked_assignments)
                schedule = assign_nurses_to_patients(
                    nurses,
                    patients,
                    history,
                    max_row_diff=max_row_difference,
                    locked_assignments=locked_assignments,
                )
            except ScheduleInfeasibleError:
                error = "No feasible schedule was found for the current inputs."
                diagnostics = diagnose_schedule_constraints(
                    nurses,
                    patients,
                    max_row_difference,
                    locked_assignments,
                )
            except (ValueError, KeyError) as exc:
                error = str(exc)
            except ScheduleSolverError as exc:
                error = str(exc)
            except RuntimeError as exc:
                error = (
                    f"{exc} Check nurse capacities, the row constraint, "
                    "and continuity locks."
                )

    return render_template(
        "index.html", patients=patients, schedule=schedule,
        max_row_diff=max_row_difference, version=version, nurses=nurses,
        nurse_count=nurse_count, error=error, warnings=warnings,
        continuity_preview=continuity_preview,
        has_continuity_locks=has_continuity_locks,
        diagnostics=diagnostics,
    )


@app.route("/assignments.csv", methods=["POST"])
def download_assignments_csv():
    """Download a generated schedule as a continuity-ready CSV."""
    nurses, patients, _ = load_data()
    try:
        schedule = json.loads(request.form["schedule_json"])
        if not isinstance(schedule, list):
            raise ValueError("Schedule data must be a list.")
        csv_text = assignments_to_csv(schedule, nurses, patients)
    except (KeyError, TypeError, ValueError):
        app.logger.warning(
            "Invalid schedule CSV download request.",
            exc_info=True,
        )
        return "Invalid schedule data provided.", 400
    return send_file(
        io.BytesIO(csv_text.encode("utf-8")),
        mimetype="text/csv",
        as_attachment=True,
        download_name="nurse_patient_assignments.csv",
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
