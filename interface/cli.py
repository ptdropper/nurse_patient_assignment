"""Command-line entry point for displaying a nurse-patient schedule."""

from scheduler.solver import load_data
from scheduler.scheduler import assign_nurses_to_patients


def main():
    """Load scheduling data, generate a schedule, and print the assignments."""
    nurses, patients, history = load_data()
    schedule = assign_nurses_to_patients(nurses, patients, history)
    print("\nSchedule for Tomorrow:")
    for entry in schedule:
        print(f"Nurse {entry['nurse']} is assigned to patients {entry['patients']}")

if __name__ == "__main__":
    main()