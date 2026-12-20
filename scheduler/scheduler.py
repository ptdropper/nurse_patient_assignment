"""Build nurse-to-patient schedules with the OR-Tools CP-SAT solver."""

from ortools.sat.python import cp_model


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
        RuntimeError: If the solver cannot find a feasible schedule.
    """
    locked_assignments = locked_assignments or {}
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

    model = cp_model.CpModel()
    assignments = {}
    for nurse in nurses:
        for patient in patients:
            assignments[(nurse['id'], patient['id'])] = model.NewBoolVar(f'nurse_{nurse["id"]}_patient_{patient["id"]}')

    row_numbers = sorted(set(patient['row'] for patient in patients))
    min_row, max_row = min(row_numbers), max(row_numbers)
    half_max_row = max_row_diff // 2

    for nurse in nurses:
        center_row = model.NewIntVar(min_row, max_row, f"nurse_{nurse['id']}_center_row")

        # Each nurse must be assigned between 3 and 6 patients
        model.Add(sum(assignments[(nurse['id'], patient['id'])] for patient in patients) >= 3)
        model.Add(sum(assignments[(nurse['id'], patient['id'])] for patient in patients) <= 6)

        # Total complexity constraint
        model.Add(
            sum(assignments[(nurse['id'], patient['id'])] * patient['complexity'] for patient in patients)
            <= nurse['max_capacity']
        )

        # --- Row clustering constraint ---
        for patient in patients:
            # diff = |patient_row - center_row|
            diff = model.NewIntVar(0, max_row - min_row, f'diff_{nurse["id"]}_{patient["id"]}')
            model.AddAbsEquality(diff, patient['row'] - center_row)
            model.Add(diff <= half_max_row).OnlyEnforceIf(assignments[(nurse['id'], patient['id'])])
            # Only allow assignment if within range
            model.Add(diff <= half_max_row).OnlyEnforceIf(assignments[(nurse['id'], patient['id'])])

    # Each patient assigned to exactly one nurse
    for patient in patients:
        model.Add(
            sum(assignments[(nurse['id'], patient['id'])] for nurse in nurses) == 1
        )

    for patient_id, nurse_id in locked_assignments.items():
        model.Add(assignments[(nurse_id, patient_id)] == 1)

    # Solve the model
    solver = cp_model.CpSolver()
    status = solver.Solve(model)

    if status == cp_model.OPTIMAL:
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
    else:
        raise RuntimeError("No feasible schedule found for the current constraints.")