import pytest

from scheduler.scheduler import assign_nurses_to_patients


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
