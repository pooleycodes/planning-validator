import pytest

from planning_validator.pipeline import (
    InvalidFileError,
    Summary,
    check_columns,
    check_dates,
    check_geometry,
    check_name,
    check_organisation,
    check_reference,
    check_rows,
    check_url,
    normalise,
    run_pipeline,
)
from planning_validator.spec import KNOWN_COLUMNS, REQUIRED_COLUMNS
from planning_validator.tasks import read_csv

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


# ---------- check_organisation ----------


@pytest.mark.parametrize(
    ("organisation", "expected"),
    [
        ("local-authority:DEMO", []),
        ("local-authority:ABC123", []),
        ("", ["missing_value"]),
        ("DEMO", ["invalid_organisation"]),
        ("local-authority:", ["invalid_organisation"]),
        ("local-authority:demo", ["invalid_organisation"]),
        ("local-authority:DEMO!", ["invalid_organisation"]),
    ],
    ids=["valid", "valid-digits", "missing", "no-prefix", "no-code", "lowercase", "trailing-junk"],
)
def test_check_organisation(organisation, expected):
    issues = check_organisation(row(organisation=organisation), 2)

    assert [i.type for i in issues] == expected


# ---------- check_dates ----------


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        ("", "", []),
        ("1975-04-01", "", []),
        ("2010-05-01", "2010-05-01", []),
        ("2024-02-29", "", []),
        ("31/03/1985", "", [("start-date", "invalid_date")]),
        ("2001-02-30", "", [("start-date", "invalid_date")]),
        ("2023-02-29", "", [("start-date", "invalid_date")]),
        ("20010101", "", [("start-date", "invalid_date")]),
        ("", "not-a-date", [("end-date", "invalid_date")]),
        ("2010-05-01", "2005-01-01", [("end-date", "end_before_start")]),
        ("bad", "2005-01-01", [("start-date", "invalid_date")]),
    ],
    ids=[
        "both-empty",
        "start-only",
        "same-day",
        "leap-day",
        "uk-format",
        "no-30-feb",
        "not-leap-year",
        "no-dashes",
        "bad-end",
        "end-before-start",
        "no-compare-if-invalid",
    ],
)
def test_check_dates(start, end, expected):
    issues = check_dates(row(**{"start-date": start, "end-date": end}), 2)

    assert [(i.field, i.type) for i in issues] == expected


def test_end_before_start_message_shows_both_dates():
    [issue] = check_dates(row(**{"start-date": "2010-05-01", "end-date": "2005-01-01"}), 10)

    assert issue.row == 10
    assert "2005-01-01" in issue.message
    assert "2010-05-01" in issue.message


# ---------- check_url ----------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("", []),
        ("https://example.gov.uk/ca/market-square", []),
        ("http://example.gov.uk", []),
        ("not-a-url", ["invalid_url"]),
        ("example.gov.uk/ca", ["invalid_url"]),
        ("ftp://example.gov.uk", ["invalid_url"]),
        ("https://", ["invalid_url"]),
    ],
    ids=["empty", "https", "http", "no-scheme-or-host", "no-scheme", "wrong-scheme", "no-host"],
)
def test_check_url(url, expected):
    issues = check_url(row(**{"documentation-url": url}), 2)

    assert [i.type for i in issues] == expected


# ---------- check_geometry ----------

SQUARE = "POLYGON((-1.10 52.60,-1.09 52.60,-1.09 52.61,-1.10 52.61,-1.10 52.60))"


@pytest.mark.parametrize(
    ("geometry", "expected"),
    [
        (SQUARE, []),
        (f"MULTIPOLYGON((({SQUARE[9:-2]})))", []),
        ("", ["missing_value"]),
        ("POLYGON((garbage))", ["invalid_wkt"]),
        ("not a shape", ["invalid_wkt"]),
        ("POINT(-1.10 52.60)", ["invalid_geometry"]),
        ("POLYGON((-1.10 52.60,-1.09 52.60,-1.10 52.60))", ["invalid_geometry"]),
        ("POLYGON((0 0,1 1,1 0,0 1,0 0))", ["invalid_geometry"]),
        ("POLYGON EMPTY", ["invalid_geometry"]),
        ("POLYGON((52.60 -1.10,52.60 -1.09,52.61 -1.09,52.61 -1.10,52.60 -1.10))", ["outside_bounds"]),
    ],
    ids=[
        "polygon",
        "multipolygon",
        "missing",
        "bad-wkt",
        "not-wkt",
        "point",
        "too-few-points",
        "self-intersecting",
        "empty",
        "lat-long-swapped",
    ],
)
def test_check_geometry(geometry, expected):
    issues = check_geometry(row(geometry=geometry), 2)

    assert [i.type for i in issues] == expected


def test_swapped_coordinates_message_hints_at_order():
    [issue] = check_geometry(row(geometry="POLYGON((52.60 -1.10,52.60 -1.09,52.61 -1.09,52.61 -1.10,52.60 -1.10))"), 4)

    assert "longitude, latitude order" in issue.message


# ---------- whole pipeline: the brief's sample file ----------


def test_sample_file_gives_expected_results(sample_csv):
    summary, issues = run_pipeline(*read_csv(sample_csv))

    assert summary == Summary(total_rows=12, valid_rows=3, invalid_rows=9, errors=10, warnings=1)
    assert [(i.row, i.field, i.type) for i in issues] == [
        (1, "ward", "unexpected_column"),
        (4, "geometry", "outside_bounds"),
        (5, "reference", "missing_value"),
        (6, "reference", "duplicate_reference"),
        (7, "geometry", "invalid_geometry"),
        (8, "start-date", "invalid_date"),
        (9, "start-date", "invalid_date"),
        (10, "end-date", "end_before_start"),
        (11, "documentation-url", "invalid_url"),
        (12, "name", "missing_value"),
        (12, "organisation", "invalid_organisation"),
    ]
