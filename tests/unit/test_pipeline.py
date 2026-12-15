import pytest

from planning_validator.pipeline import InvalidFileError, check_columns
from planning_validator.spec import KNOWN_COLUMNS, REQUIRED_COLUMNS

# Column Checking


def test_all_known_columns_give_no_issues():
    assert check_columns(KNOWN_COLUMNS) == []


def test_missing_optional_columns_are_fine():
    assert check_columns(REQUIRED_COLUMNS) == []


def test_all_missing_required_columns_are_reported_together():
    with pytest.raises(InvalidFileError) as exc:
        check_columns(["reference", "organisation"])

    assert [(i.row, i.field, i.type, i.severity) for i in exc.value.issues] == [
        (1, "name", "missing_column", "error"),
        (1, "geometry", "missing_column", "error"),
    ]


def test_unexpected_column_is_a_warning_on_row_1():
    issues = check_columns([*KNOWN_COLUMNS, "ward"])

    assert [(i.row, i.field, i.type, i.severity) for i in issues] == [
        (1, "ward", "unexpected_column", "warning"),
    ]
