"""CSV helpers for carrying nurse-patient assignments between assessments."""

import csv
import io


class ContinuityCsvError(ValueError):
    """Raised when an uploaded continuity CSV cannot be used."""


def _spreadsheet_safe_text(value):
    """Prevent exported names from being interpreted as spreadsheet formulas."""
    text = str(value or "")
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{text}"
    return text


def parse_continuity_csv(csv_text, nurses, patients):
    """Parse hard-locked assignments from a CSV document.

    CSV columns ``patient_id`` and ``nurse_id`` are required. Additional
    columns, such as names for readability, are ignored.

    Returns:
        tuple[dict, list[str]]: Patient-to-nurse ID mapping and warnings for
        patients that are no longer in the current census.
    """
    try:
        reader = csv.DictReader(io.StringIO(csv_text), strict=True)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)):
            raise ContinuityCsvError("CSV contains duplicate column names.")
        if not {"patient_id", "nurse_id"}.issubset(headers):
            raise ContinuityCsvError(
                "CSV must include patient_id and nurse_id columns."
            )

        nurse_ids = {int(nurse["id"]) for nurse in nurses}
        patient_ids = {int(patient["id"]) for patient in patients}
        assignments = {}
        warnings = []
        seen_patient_ids = set()

        for line_number, row in enumerate(reader, start=2):
            if None in row:
                raise ContinuityCsvError(
                    f"CSV row {line_number} has more values than the header."
                )
            if not row or all(
                value is None or not value.strip() for value in row.values()
            ):
                continue
            try:
                patient_id = int((row.get("patient_id") or "").strip())
                nurse_id = int((row.get("nurse_id") or "").strip())
            except ValueError as exc:
                raise ContinuityCsvError(
                    f"CSV row {line_number} must contain numeric patient_id and nurse_id values."
                ) from exc

            if patient_id <= 0 or nurse_id <= 0:
                raise ContinuityCsvError(
                    f"CSV row {line_number} must contain positive IDs."
                )
            if patient_id in seen_patient_ids:
                raise ContinuityCsvError(
                    f"Patient {patient_id} appears more than once in the CSV."
                )
            seen_patient_ids.add(patient_id)

            if nurse_id not in nurse_ids:
                raise ContinuityCsvError(
                    f"CSV row {line_number} references unknown nurse ID {nurse_id}."
                )
            if patient_id not in patient_ids:
                warnings.append(
                    f"Patient ID {patient_id} is not in the current census; its row was ignored."
                )
                continue
            assignments[patient_id] = nurse_id
    except csv.Error as exc:
        raise ContinuityCsvError(f"Could not read the CSV: {exc}") from exc

    return assignments, warnings


def assignments_to_csv(schedule, nurses, patients):
    """Serialize a generated schedule as a readable, ID-keyed CSV string."""
    nurse_by_id = {int(nurse["id"]): nurse for nurse in nurses}
    patient_by_id = {int(patient["id"]): patient for patient in patients}
    output = io.StringIO(newline="")
    writer = csv.DictWriter(
        output,
        fieldnames=("patient_id", "patient_name", "nurse_id", "nurse_name"),
    )
    writer.writeheader()
    seen_patient_ids = set()

    for entry in schedule:
        nurse_id = int(entry["nurse_id"])
        if nurse_id not in nurse_by_id:
            raise ValueError(f"Schedule contains unknown nurse ID {nurse_id}.")
        for patient_id in entry["patients"]:
            patient_id = int(patient_id)
            if patient_id not in patient_by_id:
                raise ValueError(f"Schedule contains unknown patient ID {patient_id}.")
            if patient_id in seen_patient_ids:
                raise ValueError(
                    f"Patient {patient_id} appears more than once in the schedule."
                )
            seen_patient_ids.add(patient_id)
            writer.writerow({
                "patient_id": patient_id,
                "patient_name": _spreadsheet_safe_text(
                    patient_by_id[patient_id].get("name", "")
                ),
                "nurse_id": nurse_id,
                "nurse_name": _spreadsheet_safe_text(
                    nurse_by_id[nurse_id].get("name", "")
                ),
            })

    if seen_patient_ids != set(patient_by_id):
        raise ValueError("Schedule must assign every current patient exactly once.")
    return output.getvalue()
