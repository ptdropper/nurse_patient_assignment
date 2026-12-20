"""Build nurse-to-patient schedules with the OR-Tools CP-SAT solver."""

from ortools.sat.python import cp_model


class ScheduleInfeasibleError(RuntimeError):
    """Raised when the solver proves that no schedule satisfies all rules."""


class ScheduleSolverError(RuntimeError):
    """Raised when the solver cannot determine whether a schedule exists."""


def _validate_locked_assignments(nurses, patients, locked_assignments):
    """Reject locks that refer to nurse or patient IDs outside the census."""
    nurse_ids = {nurse["id"] for nurse in nurses}
    patient_ids = {patient["id"] for patient in patients}
    for patient_id, nurse_id in locked_assignments.items():
        if patient_id not in patient_ids:
            raise ValueError(
                f"Locked assignment references unknown patient ID {patient_id}."
            )
        if nurse_id not in nurse_ids:
            raise ValueError(
                f"Locked assignment references unknown nurse ID {nurse_id}."
            )


def _build_assignment_model(
    nurses,
    patients,
    max_row_diff,
    locked_assignments,
    enforce_patient_counts=True,
    enforce_capacity=True,
    enforce_rows=True,
    enforce_locks=True,
):
    """Build the CP-SAT assignment model with selectable rule groups."""
    model = cp_model.CpModel()
    assignments = {}
    for nurse in nurses:
        for patient in patients:
            assignments[(nurse['id'], patient['id'])] = model.NewBoolVar(
                f'nurse_{nurse["id"]}_patient_{patient["id"]}'
            )

    row_numbers = [patient['row'] for patient in patients]
    min_row = min(row_numbers, default=0)
    max_row = max(row_numbers, default=0)
    half_max_row = max_row_diff // 2

    for nurse in nurses:
        nurse_assignments = [
            assignments[(nurse['id'], patient['id'])] for patient in patients
        ]
        if enforce_patient_counts:
            model.Add(sum(nurse_assignments) >= 3)
            model.Add(sum(nurse_assignments) <= 6)

        if enforce_capacity:
            model.Add(
                sum(
                    assignments[(nurse['id'], patient['id'])]
                    * patient['complexity']
                    for patient in patients
                )
                <= nurse['max_capacity']
            )

        if enforce_rows and patients:
            center_row = model.NewIntVar(
                min_row, max_row, f"nurse_{nurse['id']}_center_row"
            )
            for patient in patients:
                diff = model.NewIntVar(
                    0, max_row - min_row,
                    f'diff_{nurse["id"]}_{patient["id"]}',
                )
                model.AddAbsEquality(diff, patient['row'] - center_row)
                model.Add(diff <= half_max_row).OnlyEnforceIf(
                    assignments[(nurse['id'], patient['id'])]
                )

    for patient in patients:
        model.Add(
            sum(
                assignments[(nurse['id'], patient['id'])]
                for nurse in nurses
            )
            == 1
        )

    if enforce_locks:
        for patient_id, nurse_id in locked_assignments.items():
            model.Add(assignments[(nurse_id, patient_id)] == 1)

    return model, assignments


def _run_solver(model):
    solver = cp_model.CpSolver()
    status = solver.Solve(model)
    return solver, status


def assign_nurses_to_patients(
    nurses, patients, history, max_row_diff, locked_assignments=None
):
    """Assign each patient to a nurse while respecting capacity and row limits.

    Each nurse is assigned between three and six patients, within their
    complexity capacity. Assigned patients must be within
    ``max_row_diff // 2`` rows of the nurse's selected center row. ``history``
    is accepted for compatibility but is not currently used.

    Args:
        nurses: Nurse records containing ``id``, ``name``, and ``max_capacity``.
        patients: Patient records containing ``id``, ``row``, and ``complexity``.
        history: Previous assignment data; currently unused.
        max_row_diff: Maximum row-difference setting used to calculate the
            permitted distance from each nurse's center row.
        locked_assignments: Optional mapping of patient IDs to nurse IDs that
            must be preserved in the resulting schedule.

    Returns:
        list[dict]: Nurse names and their assigned patient IDs.

    Raises:
        ValueError: If a locked assignment refers to an unknown ID.
        ScheduleInfeasibleError: If no schedule satisfies all constraints.
        ScheduleSolverError: If the solver cannot determine feasibility.
    """
    locked_assignments = locked_assignments or {}
    _validate_locked_assignments(nurses, patients, locked_assignments)
    model, assignments = _build_assignment_model(
        nurses, patients, max_row_diff, locked_assignments
    )
    solver, status = _run_solver(model)

    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        schedule = []
        for nurse in nurses:
            assigned_patients = [
                patient['id']
                for patient in patients
                if solver.Value(assignments[(nurse['id'], patient['id'])])
            ]
            schedule.append({
                "nurse": nurse['name'],
                "nurse_id": nurse['id'],
                "patients": assigned_patients,
            })
        return schedule
    if status == cp_model.INFEASIBLE:
        raise ScheduleInfeasibleError(
            "No feasible schedule found for the current constraints."
        )
    if status == cp_model.MODEL_INVALID:
        raise ScheduleSolverError(
            "The assignment model is invalid; check the nurse and patient data."
        )
    raise ScheduleSolverError(
        f"The solver stopped with status {solver.StatusName(status)} "
        "before proving whether a schedule exists."
    )


def diagnose_schedule_constraints(
    nurses, patients, max_row_diff, locked_assignments=None
):
    """Report concrete checks and rule groups contributing to infeasibility.

    Rule-group tests relax one category at a time; they are helpful clues, not
    necessarily a mathematically minimal conflict set.
    """
    locked_assignments = locked_assignments or {}
    _validate_locked_assignments(nurses, patients, locked_assignments)
    findings = []
    nurse_count = len(nurses)
    patient_count = len(patients)

    if nurse_count == 0:
        findings.append(
            "No nurses are configured, so patients cannot be assigned."
        )
    elif not 3 * nurse_count <= patient_count <= 6 * nurse_count:
        findings.append(
            f"There are {patient_count} patients for {nurse_count} nurses. "
            f"The 3-to-6-patient rule requires between {3 * nurse_count} "
            f"and {6 * nurse_count} patients."
        )

    nurses_by_id = {nurse["id"]: nurse for nurse in nurses}
    patients_by_id = {patient["id"]: patient for patient in patients}
    patients_by_nurse = {nurse["id"]: [] for nurse in nurses}
    for patient_id, nurse_id in locked_assignments.items():
        patients_by_nurse[nurse_id].append(patients_by_id[patient_id])

    half_max_row = max_row_diff // 2
    for nurse_id, locked_patients in patients_by_nurse.items():
        nurse = nurses_by_id[nurse_id]
        nurse_name = nurse.get("name", str(nurse_id))
        locked_count = len(locked_patients)
        locked_complexity = sum(
            patient["complexity"] for patient in locked_patients
        )
        if locked_count > 6:
            findings.append(
                f"{nurse_name} has {locked_count} locked patients, above the "
                "maximum of 6. Remove or change some CSV locks."
            )
        if locked_complexity > nurse["max_capacity"]:
            findings.append(
                f"{nurse_name}'s locked patients have complexity "
                f"{locked_complexity}, above capacity "
                f"{nurse['max_capacity']}. Increase capacity or change locks."
            )
        if locked_patients:
            locked_rows = [patient["row"] for patient in locked_patients]
            row_span = max(locked_rows) - min(locked_rows)
            if row_span > 2 * half_max_row:
                findings.append(
                    f"{nurse_name}'s locked patients span rows "
                    f"{min(locked_rows)}-{max(locked_rows)} (difference "
                    f"{row_span}); the current row setting allows at most "
                    f"{2 * half_max_row}. Change the row setting or locks."
                )

    if nurses and patients:
        total_complexity = sum(patient["complexity"] for patient in patients)
        total_capacity = sum(nurse["max_capacity"] for nurse in nurses)
        if total_complexity > total_capacity:
            findings.append(
                f"Total patient complexity is {total_complexity}, but combined "
                f"nurse capacity is {total_capacity}. Increase capacity or "
                "reduce the census/complexity."
            )
        max_capacity = max(nurse["max_capacity"] for nurse in nurses)
        for patient in patients:
            if patient["complexity"] > max_capacity:
                findings.append(
                    f"Patient {patient['id']} has complexity "
                    f"{patient['complexity']}, greater than every nurse's "
                    f"capacity (maximum {max_capacity})."
                )

    relaxations = (
        (
            {"enforce_locks": False},
            "A schedule is found when all continuity locks are removed. "
            "Review the CSV; one or more locks conflict with other rules.",
        ),
        (
            {"enforce_patient_counts": False},
            "A schedule is found when the 3-to-6-patient limits are relaxed. "
            "Review the census size and configured nurse count.",
        ),
        (
            {"enforce_capacity": False},
            "A schedule is found when nurse complexity capacities are relaxed. "
            "Increase capacities or reduce patient complexity.",
        ),
        (
            {"enforce_rows": False},
            "A schedule is found when row clustering is relaxed. Increase the "
            "allowed row difference or review locked patient locations.",
        ),
    )
    for relaxed_rules, message in relaxations:
        model, _ = _build_assignment_model(
            nurses,
            patients,
            max_row_diff,
            locked_assignments,
            **relaxed_rules,
        )
        _, status = _run_solver(model)
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            findings.append(message)

    if not findings:
        findings.append(
            "No single constraint check identified the cause. The conflict may "
            "involve several rules together. Try removing some continuity locks, "
            "adjusting nurse capacity or count, or increasing the row setting."
        )

    return findings