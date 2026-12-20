import csv
import io

import pytest

from scheduler.continuity import (
    ContinuityCsvError,
    assignments_to_csv,
    parse_continuity_csv,
)


NURSES = [{"id": 1, "name": "Damon"}, {"id": 2, "name": "Nurse B"}]
PATIENTS = [{"id": 10, "name": "Jeff"}, {"id": 11, "name": "Patient 11"}]


def test_parse_continuity_csv_reads_ids_and_ignores_discharged_patients():
    assignments, warnings = parse_continuity_csv(
        "patient_id,patient_name,nurse_id,nurse_name\n"
        "10,Jeff,1,Damon\n"
        "99,Discharged,2,Nurse B\n",
        NURSES,
        PATIENTS,
    )

    assert assignments == {10: 1}
    assert warnings == [
        "Patient ID 99 is not in the current census; its row was ignored."
    ]


@pytest.mark.parametrize(
    ("csv_text", "message"),
    [
        ("patient_id,nurse_id\n10,1\n10,2\n", "appears more than once"),
        ("patient_id,nurse_id\n10,8\n", "unknown nurse ID 8"),
        ("patient,nurse\n10,1\n", "must include patient_id and nurse_id"),
        ("patient_id,nurse_id\nJeff,Damon\n", "must contain numeric"),
    ],
)
def test_parse_continuity_csv_rejects_invalid_rows(csv_text, message):
    with pytest.raises(ContinuityCsvError, match=message):
        parse_continuity_csv(csv_text, NURSES, PATIENTS)


def test_assignments_to_csv_exports_round_trip_continuity_ids():
    schedule = [
        {"nurse_id": 1, "nurse": "Damon", "patients": [10]},
        {"nurse_id": 2, "nurse": "Nurse B", "patients": [11]},
    ]

    csv_text = assignments_to_csv(schedule, NURSES, PATIENTS)
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assignments, warnings = parse_continuity_csv(csv_text, NURSES, PATIENTS)

    assert [(row["patient_id"], row["nurse_id"]) for row in rows] == [
        ("10", "1"),
        ("11", "2"),
    ]
    assert assignments == {10: 1, 11: 2}
    assert warnings == []


def test_assignments_to_csv_escapes_spreadsheet_formula_names():
    schedule = [{"nurse_id": 1, "nurse": "=1+1", "patients": [10, 11]}]
    patients = [
        {"id": 10, "name": "=HYPERLINK(\"https://example.test\")"},
        {"id": 11, "name": "Patient 11"},
    ]

    rows = list(csv.DictReader(io.StringIO(
        assignments_to_csv(schedule, [{"id": 1, "name": "=SUM(1,1)"}], patients)
    )))

    assert rows[0]["patient_name"].startswith("'=")
    assert rows[0]["nurse_name"].startswith("'=")
