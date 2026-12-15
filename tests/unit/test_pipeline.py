import pytest

from planning_validator.pipeline import InvalidFileError, check_columns, check_name, check_reference, check_rows, normalise
from planning_validator.spec import KNOWN_COLUMNS, REQUIRED_COLUMNS

VALID_ROW = {
    "reference": "CA01",
    "name": "Market Square",
    "organisation": "local-authority:DEMO",
    "geometry": "POLYGON((-1.10 52.60,-1.09 52.60,-1.09 52.61,-1.10 52.61,-1.10 52.60))",
    "start-date": "1975-04-01",
    "end-date": "",
    "documentation-url": "https://example.gov.uk/ca/market-square",
}


def row(**values):
    return {column: "" for column in KNOWN_COLUMNS} | values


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


# ---------- normalise ----------


def test_normalise_fills_missing_columns_and_trims():
    [clean] = normalise([{"reference": " CA01 ", "name": None, "ward": "North"}])

    assert clean["reference"] == "CA01"  # trimmed
    assert clean["name"] == ""  # None becomes ""
    assert clean["start-date"] == ""  # a missing column becomes ""
    assert "ward" not in clean  # unknown columns are dropped


# ---------- check_name ----------


@pytest.mark.parametrize(
    ("name", "expected"),
    [("Market Square", []), ("", ["missing_value"])],
    ids=["present", "missing"],
)
def test_check_name(name, expected):
    assert [i.type for i in check_name(row(name=name), 2)] == expected


# ---------  Reference checking ----------


@pytest.mark.parametrize(
    ("reference", "seen", "expected"),
    [
        ("CA01", {}, []),  # new reference: fine
        ("", {}, ["missing_value"]),  # empty
        ("CA01", {"CA01": 2}, ["duplicate_reference"]),  # used before
        ("CA02", {"CA01": 2}, []),  # different reference: fine
    ],
    ids=["new", "missing", "duplicate", "different"],
)
def test_check_reference(reference, seen, expected):
    issues = check_reference(row(reference=reference), 5, seen)

    assert [i.type for i in issues] == expected


def test_duplicate_reference_message_points_at_first_row():
    [issue] = check_reference(row(reference="CA01"), 4, {"CA01": 2})

    assert issue.row == 4
    assert "row 2" in issue.message


def test_new_reference_is_remembered():
    seen = {}

    check_reference(row(reference="CA01"), 2, seen)

    assert seen == {"CA01": 2}


def test_duplicate_does_not_overwrite_first_row():
    seen = {"CA01": 2}

    check_reference(row(reference="CA01"), 6, seen)

    assert seen == {"CA01": 2}


# ---------- check_rows ----------


@pytest.mark.parametrize(
    ("rows", "expected_issues", "expected_invalid"),
    [
        (
            [VALID_ROW, VALID_ROW | {"reference": "CA02"}],
            [],
            0,
        ),
        (
            [VALID_ROW, VALID_ROW | {"reference": "CA02", "name": ""}],
            [(3, "name", "missing_value")],
            1,
        ),
        (
            [VALID_ROW | {"reference": "", "name": ""}],
            [(2, "reference", "missing_value"), (2, "name", "missing_value")],
            1,
        ),
        (
            [VALID_ROW, VALID_ROW | {"name": "Other"}],
            [(3, "reference", "duplicate_reference")],
            1,
        ),
    ],
    ids=["all-valid", "one-bad-row", "several-errors-one-row", "duplicate-across-rows"],
)
def test_check_rows(rows, expected_issues, expected_invalid):
    issues, invalid_rows = check_rows(rows)

    assert [(i.row, i.field, i.type) for i in issues] == expected_issues
    assert invalid_rows == expected_invalid
