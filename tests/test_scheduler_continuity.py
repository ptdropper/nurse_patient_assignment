import pytest

from scheduler.scheduler import (
    assign_nurses_to_patients,
    diagnose_schedule_constraints,
)


def make_nurses(capacities=(6, 6)):
    return [
        {"id": index, "name": f"Nurse {index}", "max_capacity": capacity}
        for index, capacity in enumerate(capacities, start=1)
    ]


def make_patients(count=6):
    return [
        {"id": index, "row": 1, "complexity": 1}
        for index in range(1, count + 1)
    ]


def test_locked_assignments_are_kept_in_generated_schedule():
    schedule = assign_nurses_to_patients(
        make_nurses(),
        make_patients(),
        history=[],
        max_row_diff=0,
        locked_assignments={1: 2},
    )

    nurse_for_patient = {
        patient_id: entry["nurse_id"]
        for entry in schedule
        for patient_id in entry["patients"]
    }
    assert nurse_for_patient[1] == 2


def test_infeasible_locked_assignments_raise_clear_error():
    with pytest.raises(RuntimeError, match="No feasible schedule"):
        assign_nurses_to_patients(
            make_nurses((6, 2)),
            make_patients(),
            history=[],
            max_row_diff=0,
            locked_assignments={1: 2, 2: 2, 3: 2},
        )


def test_diagnostics_identify_locked_capacity_conflict():
    findings = diagnose_schedule_constraints(
        make_nurses((6, 2)),
        make_patients(),
        max_row_diff=0,
        locked_assignments={1: 2, 2: 2, 3: 2},
    )

    assert any("locked patients have complexity 3" in item for item in findings)
    assert any("capacities are relaxed" in item for item in findings)


def test_diagnostics_identify_patient_count_mismatch():
    findings = diagnose_schedule_constraints(
        make_nurses(),
        make_patients(count=5),
        max_row_diff=0,
    )

    assert any("5 patients for 2 nurses" in item for item in findings)
    assert any("3-to-6-patient limits are relaxed" in item for item in findings)


def test_diagnostics_identify_locked_row_conflict():
    patients = make_patients()
    patients[0]["row"] = 1
    patients[1]["row"] = 2
    findings = diagnose_schedule_constraints(
        make_nurses(),
        patients,
        max_row_diff=0,
        locked_assignments={1: 1, 2: 1},
    )

    assert any("locked patients span rows 1-2" in item for item in findings)
    assert any("row clustering is relaxed" in item for item in findings)


@pytest.mark.parametrize(
    ("locked_assignments", "message"),
    [
        ({99: 1}, "unknown patient ID 99"),
        ({1: 99}, "unknown nurse ID 99"),
    ],
)
def test_unknown_locked_assignment_ids_are_rejected(locked_assignments, message):
    with pytest.raises(ValueError, match=message):
        assign_nurses_to_patients(
            make_nurses(),
            make_patients(),
            history=[],
            max_row_diff=0,
            locked_assignments=locked_assignments,
        )
