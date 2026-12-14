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
used by the scheduling constraints.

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

## Tests

Run the test suite from the project root with:

```bash
python -m pytest
```

## Dependencies

The project requires Python 3.12 or later and uses Google OR-Tools for
constraint solving and Flask for the web interface.

