import re
from datetime import date
from urllib.parse import urlparse

import shapely
from shapely.errors import ShapelyError

from planning_validator.schemas import Issue, Severity, Summary
from planning_validator.spec import (
    DATE_PATTERN,
    ENGLAND_BOUNDS,
    GEOMETRY_TYPES,
    ISSUE_SEVERITY,
    KNOWN_COLUMNS,
    ORGANISATION_PATTERN,
    REQUIRED_COLUMNS,
    URL_SCHEMES,
)

Row = dict[str, str | None]
CleanRow = dict[str, str]


class InvalidFileError(Exception):
    """The file can't continue through the pipeline to be checked. The issues will explain why."""

    def __init__(self, issues: list[Issue]):
        super().__init__(issues[0].message)
        self.issues = issues


# ---------- Orchestration ----------


def run_pipeline(columns: list[str], rows: list[Row]) -> tuple[Summary, list[Issue]]:
    issues = check_columns(columns)
    clean_rows = normalise(rows)
    row_issues, invalid_rows = check_rows(clean_rows)
    issues.extend(row_issues)
    return build_summary(len(rows), invalid_rows, issues), issues


# ---------- Columns ----------


def check_columns(columns: list[str]) -> list[Issue]:
    missing = [
        make_issue(1, column, "missing_column", f"The required column '{column}' is missing")
        for column in REQUIRED_COLUMNS
        if column not in columns
    ]
    # Stop processing
    if missing:
        raise InvalidFileError(missing)

    return [
        make_issue(1, column, "unexpected_column", f"The column '{column}' is not in the specification")
        for column in columns
        if column not in KNOWN_COLUMNS
    ]


# ---------- Normalise ----------


def normalise(rows: list[Row]) -> list[CleanRow]:
    """Give every row every known column, as a trimmed string ("" if missing)."""
    return [{column: (row.get(column) or "").strip() for column in KNOWN_COLUMNS} for row in rows]


# ---------- Rows ----------


def check_rows(rows: list[CleanRow]) -> tuple[list[Issue], int]:
    issues: list[Issue] = []
    invalid_rows = 0
    seen_references: dict[str, int] = {}  # reference -> row it first appeared on

    for row_number, row in enumerate(rows, start=2):  # the header is row 1
        row_issues = [
            *check_reference(row, row_number, seen_references),
            *check_name(row, row_number),
            *check_organisation(row, row_number),
            *check_geometry(row, row_number),
            *check_dates(row, row_number),
            *check_url(row, row_number),
        ]
        if any(issue.severity == Severity.ERROR for issue in row_issues):
            invalid_rows += 1
        issues.extend(row_issues)

    return issues, invalid_rows


# ---------- Field checks: each returns a list, empty if the value is fine ----------


def check_reference(row: CleanRow, row_number: int, seen: dict[str, int]) -> list[Issue]:
    reference = row["reference"]
    if not reference:
        return [make_issue(row_number, "reference", "missing_value", "Enter a reference")]
    if reference in seen:
        return [
            make_issue(
                row_number,
                "reference",
                "duplicate_reference",
                f"The reference '{reference}' is already used on row {seen[reference]}",
            )
        ]
    seen[reference] = row_number
    return []


def check_name(row: CleanRow, row_number: int) -> list[Issue]:
    if not row["name"]:
        return [make_issue(row_number, "name", "missing_value", "Enter a name")]
    return []


def check_organisation(row: CleanRow, row_number: int) -> list[Issue]:
    organisation = row["organisation"]
    if not organisation:
        return [make_issue(row_number, "organisation", "missing_value", "Enter an organisation")]
    if not re.fullmatch(ORGANISATION_PATTERN, organisation):
        return [
            make_issue(
                row_number,
                "organisation",
                "invalid_organisation",
                f"The organisation '{organisation}' must be in the format local-authority:<CODE>, for example local-authority:DEMO",
            )
        ]
    return []


def check_geometry(row: CleanRow, row_number: int) -> list[Issue]:
    text = row["geometry"]
    # Empty
    if not text:
        return [make_issue(row_number, "geometry", "missing_value", "Enter a geometry")]

    # Shapely convert it
    try:
        geometry = shapely.from_wkt(text)
    except ShapelyError:
        return [make_issue(row_number, "geometry", "invalid_wkt", "The geometry is not valid WKT")]

    # Valid geom type
    if geometry.geom_type not in GEOMETRY_TYPES:
        return [
            make_issue(
                row_number,
                "geometry",
                "invalid_geometry",
                f"The geometry must be a POLYGON or MULTIPOLYGON, not {geometry.geom_type.upper()}",
            )
        ]
    # Check polygon not empty, and geometry possible
    if geometry.is_empty or not geometry.is_valid:
        reason = "it is empty" if geometry.is_empty else shapely.is_valid_reason(geometry)
        return [make_issue(row_number, "geometry", "invalid_geometry", f"The geometry is not a valid shape: {reason}")]
    # check in england
    if not ENGLAND_BOUNDS.covers(geometry):
        return [
            make_issue(
                row_number,
                "geometry",
                "outside_bounds",
                "The geometry must be within England (longitude -6.5 to 2.0, latitude 49.8 to 55.9). "
                "Check the coordinates are in longitude, latitude order",
            )
        ]
    return []


def check_dates(row: CleanRow, row_number: int) -> list[Issue]:
    issues = []
    start = parse_date(row["start-date"])
    end = parse_date(row["end-date"])

    for field, parsed in (("start-date", start), ("end-date", end)):
        if row[field] and parsed is None:
            issues.append(
                make_issue(
                    row_number,
                    field,
                    "invalid_date",
                    f"The {field} '{row[field]}' must be a real date in YYYY-MM-DD format",
                )
            )

    if start and end and end < start:
        issues.append(
            make_issue(
                row_number,
                "end-date",
                "end_before_start",
                f"The end-date {row['end-date']} must not be before the start-date {row['start-date']}",
            )
        )
    return issues


def check_url(row: CleanRow, row_number: int) -> list[Issue]:
    url = row["documentation-url"]
    if not url:
        return []
    parsed = urlparse(url)
    if parsed.scheme not in URL_SCHEMES or not parsed.netloc:
        return [
            make_issue(
                row_number,
                "documentation-url",
                "invalid_url",
                f"The documentation-url '{url}' must be a full http or https web address",
            )
        ]
    return []


# ---------- Summary and helpers ----------


def make_issue(row: int, field: str, issue_type: str, message: str) -> Issue:
    return Issue(row=row, field=field, type=issue_type, severity=ISSUE_SEVERITY[issue_type], message=message)


def build_summary(total_rows: int, invalid_rows: int, issues: list[Issue]) -> Summary:
    errors = sum(1 for issue in issues if issue.severity == Severity.ERROR)
    return Summary(
        total_rows=total_rows,
        valid_rows=total_rows - invalid_rows,
        invalid_rows=invalid_rows,
        errors=errors,
        warnings=len(issues) - errors,
    )


def parse_date(text: str) -> date | None:
    """A date only if the text is strictly YYYY-MM-DD and a real calendar date."""
    if not re.fullmatch(DATE_PATTERN, text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None
