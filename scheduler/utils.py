"""Utilities for reading and writing application data and version information."""

import json
from pathlib import Path

from scheduler.paths import SCHEDULE_FILE, VERSION_FILE, resolve_project_path


def get_static_version():
    """Read the application version string.

    Returns:
        str: The contents of the version file, or ``"unknown"`` if it cannot
        be read.
    """
    try:
        with VERSION_FILE.open(encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "unknown"


def save_schedule(schedule, filename: str | Path = SCHEDULE_FILE):
    """Write schedule data as indented JSON.

    Parent directories are created when needed. Relative paths are resolved
    from the project root.

    Args:
        schedule: JSON-serializable schedule data.
        filename: Destination path, absolute or relative to the project root.

    Raises:
        OSError: If the destination cannot be created or written.
        TypeError: If ``schedule`` is not JSON-serializable.
    """
    path = resolve_project_path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(schedule, f, indent=4)


def load_json_file(filepath: str | Path):
    """Load JSON data from an absolute or project-relative path.

    Args:
        filepath: Path to the JSON file.

    Returns:
        The value decoded from the JSON file.

    Raises:
        OSError: If the file cannot be opened.
        json.JSONDecodeError: If the file does not contain valid JSON.
    """
    path = resolve_project_path(filepath)
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)
