# Nurse Patient Assignment

## Overview
A Python application that assigns patients to nurses using nurse capacity,
patient care complexity, and patient row locations.

## Features
- Assigns each patient to exactly one nurse.
- Limits each nurse to between three and six patients and respects the nurse's
  maximum complexity capacity.
- Keeps each nurse's assigned patients within half the selected row-difference
  setting of a center row.
- Uses the OR-Tools CP-SAT solver to find an assignment satisfying the
  constraints.

Previous assignment history is loaded by the application but is not currently
used by the scheduling constraints. The web interface also supports an optional
CSV workflow for carrying active nurse-patient assignments between assessments.

In plain terms:
- This is a hospital staffing / bed-to-nurse assignment prototype.
- It aims to balance workload and keep assignments physically close together by room/row, while respecting complexity
  and capacity.
  
## Project Structure
```plaintext
.
├── data/               # Input data for nurses, patients, and history
├── interface/          # Flask web interface and CLI
├── scheduler/          # Core scheduling logic and path utilities
├── static/             # Web application assets
├── templates/          # Flask templates
├── tests/              # Unit tests
├── pyproject.toml      # Project metadata and build configuration
├── README.md           # Project documentation
└── requirements.txt    # Python dependencies
```

## Installation

Requires Python 3.12 or later. Create and activate a virtual environment, then
install the dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export PYTHONPATH=$(pwd):$PYTHONPATH
```

On Windows, activate the environment with `.venv\Scripts\activate`.

## Run the web application

Start the Flask development server from the project root:

```bash
export PYTHONPATH=$(pwd):$PYTHONPATH
python interface/web.py
```

Then open <http://127.0.0.1:5000/> in a browser. The server uses the `PORT`
environment variable when it is set.

## Data files

The application reads `nurses.json`, `patients.json`, and `history.json` from
the `data/` directory. To use a different data directory, set
`NURSE_PATIENT_DATA_DIR` to an absolute path or a path relative to the project
root before starting the application.

### Continuity-of-care CSV workflow

Use the CSV to carry selected nurse-patient assignments from one assessment to
the next. The application does not save the uploaded file for you; keep the
downloaded CSV and upload it again for each assessment where continuity is
needed.

1. Generate the current schedule and select **Download assignments as CSV**.
2. In a spreadsheet editor, keep each active patient row whose nurse assignment
   should continue. Remove rows for discharged patients, and change a
   `nurse_id` only when that patient's nurse should change.
3. Save the file as CSV. In **Optional continuity of care**, choose the edited
   file and select **Preview Continuity CSV**.
4. Review the patient-to-nurse locks and any warnings, then select **Generate
   with these locks**. Patients without a row in the file are assigned normally.
5. Download the resulting schedule as the starting CSV for the following
   assessment.

The required CSV columns are `patient_id` and `nurse_id`. For example:

```csv
patient_id,patient_name,nurse_id,nurse_name
10,Jeff,1,Damon
```

`patient_id` must match a patient in the current census, and `nurse_id` must
match a nurse in the configured roster. The exported `patient_name` and
`nurse_name` columns are informational; matching is done by ID, not by name.
Keep nurse IDs stable between assessments: changing a nurse's name does not
change the ID, but changing the roster can change which nurse an ID represents.

Every imported assignment is a hard lock for that schedule. Locks do not
override nurse patient-count limits, capacity, patient complexity, or row
constraints. If the combined locks and constraints cannot produce a schedule,
the application reports an error and runs troubleshooting checks. The results
can identify causes such as an impossible patient-to-nurse ratio, locked patients
over a nurse's capacity, locked patients spanning too many rows, or a schedule
becoming possible when a specific rule group is relaxed. These are diagnostic
clues rather than a guarantee of a single root cause; several constraints can
combine to make a schedule infeasible.
Rows for patient IDs absent from the current census are ignored with a warning;
this is useful for a discharged patient, but remove their row from the CSV so
the file clearly reflects who should continue. Invalid headers, duplicate
patient rows, and unknown nurse IDs must be corrected before scheduling.

Continuity is optional. Leave the CSV upload empty to use the normal assignment
workflow. Treat downloaded CSVs as sensitive if they contain patient names, and
store or share them according to your organization's privacy procedures.

## Tests

Run the test suite from the project root with:

```bash
python -m pytest
```

## Dependencies

The project requires Python 3.12 or later and uses Google OR-Tools for
constraint solving and Flask for the web interface.

