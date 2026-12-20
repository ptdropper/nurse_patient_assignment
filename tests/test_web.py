import json
import unittest
from io import BytesIO
import pytest
from unittest.mock import patch
from interface.web import app
from scheduler.scheduler import ScheduleInfeasibleError

@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

@patch('interface.web.load_data')
def test_index_get(mock_load_data, client):
    mock_load_data.return_value = ([], [], [])
    response = client.get('/')
    assert response.status_code == 200
    assert b"patients" in response.data

@patch('interface.web.load_data')
@patch('interface.web.assign_nurses_to_patients')
@patch('interface.web.save_schedule')
def test_index_post(mock_save_schedule, mock_assign_nurses, mock_load_data, client):
    mock_load_data.return_value = ([{'id': 1, 'name': 'Nurse A'}], [{'id': 1, 'complexity': 1}], [])
    mock_assign_nurses.return_value = [{'nurse': 'Nurse A', 'patient': 'Patient 1'}]

    response = client.post('/', data={
        'max_row_diff': '2',
        'complexity_1': '3'
    })
    assert response.status_code == 200
    #assert b"success" in response.data
    mock_save_schedule.assert_called_once()
    mock_assign_nurses.assert_called_once()


def test_index_post_invalid_data(client):
    response = client.post('/', data={'max_row_diff': '0'})
    assert response.status_code == 200


@patch('interface.web.save_schedule')
@patch('interface.web.load_data')
def test_continuity_upload_previews_valid_assignments(
    mock_load_data, mock_save_schedule, client
):
    mock_load_data.return_value = (
        [{'id': 1, 'name': 'Damon', 'max_capacity': 6}],
        [{'id': 10, 'name': 'Jeff', 'row': 1, 'complexity': 1}],
        [],
    )

    response = client.post('/', data={
        'max_row_diff': '2',
        'action': 'preview_continuity',
        'continuity_file': (
            BytesIO(b'patient_id,nurse_id\n10,1\n'),
            'continuity.csv',
        ),
    }, content_type='multipart/form-data')

    assert response.status_code == 200
    assert b'Review continuity assignments' in response.data
    assert (
        b'Select a continuity file to upload to constrain the next generated assignments'
        in response.data
    )
    assert b'Jeff' in response.data
    assert b'Damon' in response.data
    assert b'locked_assignment_10' in response.data
    assert (
        b'Reset continuity constraints and generate fresh assignments'
        in response.data
    )
    mock_save_schedule.assert_called_once()


@patch('interface.web.save_schedule')
@patch('interface.web.assign_nurses_to_patients')
@patch('interface.web.load_data')
def test_continuity_confirmation_passes_hard_locks_to_solver(
    mock_load_data, mock_assign_nurses, mock_save_schedule, client
):
    nurses = [{'id': 1, 'name': 'Damon', 'max_capacity': 6}]
    patients = [{'id': 10, 'name': 'Jeff', 'row': 1, 'complexity': 1}]
    mock_load_data.return_value = (nurses, patients, [])
    mock_assign_nurses.return_value = [
        {'nurse': 'Damon', 'nurse_id': 1, 'patients': [10]}
    ]

    response = client.post('/', data={
        'max_row_diff': '2',
        'action': 'generate',
        'locked_assignment_10': '1',
    })

    assert response.status_code == 200
    assert (
        b'Reset continuity constraints and generate fresh assignments'
        in response.data
    )
    mock_assign_nurses.assert_called_once_with(
        nurses,
        patients,
        [],
        max_row_diff=2,
        locked_assignments={10: 1},
    )


@patch('interface.web.save_schedule')
@patch('interface.web.assign_nurses_to_patients')
@patch('interface.web.load_data')
def test_reset_continuity_generates_without_locks(
    mock_load_data, mock_assign_nurses, mock_save_schedule, client
):
    nurses = [{'id': 1, 'name': 'Damon', 'max_capacity': 6}]
    patients = [{'id': 10, 'name': 'Jeff', 'row': 1, 'complexity': 1}]
    mock_load_data.return_value = (nurses, patients, [])
    mock_assign_nurses.return_value = [
        {'nurse': 'Damon', 'nurse_id': 1, 'patients': [10]}
    ]

    response = client.post('/', data={
        'max_row_diff': '2',
        'action': 'reset_continuity',
    })

    assert response.status_code == 200
    assert b'Continuity locks were cleared' in response.data
    mock_assign_nurses.assert_called_once_with(
        nurses,
        patients,
        [],
        max_row_diff=2,
        locked_assignments={},
    )
    mock_save_schedule.assert_called_once()


@patch(
    'interface.web.diagnose_schedule_constraints',
    return_value=['Damon has locked patients above capacity.'],
)
@patch('interface.web.save_schedule')
@patch(
    'interface.web.assign_nurses_to_patients',
    side_effect=ScheduleInfeasibleError('No feasible schedule found.'),
)
@patch('interface.web.load_data')
def test_infeasible_schedule_shows_diagnostic_findings(
    mock_load_data, mock_assign_nurses, mock_save_schedule,
    mock_diagnose, client
):
    nurses = [{'id': 1, 'name': 'Damon', 'max_capacity': 2}]
    patients = [{'id': 10, 'name': 'Jeff', 'row': 1, 'complexity': 3}]
    mock_load_data.return_value = (nurses, patients, [])

    response = client.post('/', data={
        'max_row_diff': '2',
        'action': 'generate',
        'locked_assignment_10': '1',
    })

    assert response.status_code == 200
    assert b'Possible causes and things to check' in response.data
    assert b'above capacity' in response.data
    assert (
        b'Reset continuity constraints and generate fresh assignments'
        in response.data
    )
    mock_diagnose.assert_called_once_with(nurses, patients, 2, {10: 1})
    mock_assign_nurses.assert_called_once()
    mock_save_schedule.assert_called_once()


@patch('interface.web.load_data')
def test_download_assignments_csv_returns_continuity_template(
    mock_load_data, client
):
    mock_load_data.return_value = (
        [{'id': 1, 'name': 'Damon', 'max_capacity': 6}],
        [{'id': 10, 'name': 'Jeff'}],
        [],
    )
    schedule = [{'nurse_id': 1, 'nurse': 'Damon', 'patients': [10]}]

    response = client.post(
        '/assignments.csv',
        data={'schedule_json': json.dumps(schedule)},
    )

    assert response.status_code == 200
    assert response.mimetype == 'text/csv'
    assert b'patient_id,patient_name,nurse_id,nurse_name' in response.data
    assert b'10,Jeff,1,Damon' in response.data


if __name__ == '__main__':
    unittest.main()
