"""Read the current Git description and write it to the version file."""

import subprocess


def get_git_version():
    """Return the version reported by ``git describe``.

    Returns:
        str: The Git description, or ``"unknown"`` if it cannot be determined.
    """
    try:
        version = subprocess.check_output(
            ['git', 'describe', '--tags', '--always'],
            stderr=subprocess.DEVNULL
        ).decode('utf-8').strip()
        return version
    except Exception:
        return "unknown"

if __name__ == "__main__":
    version = get_git_version()
    with open("version.txt", "w") as f:
        f.write(version)