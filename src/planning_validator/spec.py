"""The conservation-area specification only currently (holds what the rules are), would separate further as scaled up
columns, formats, limits and issue severities."""

from shapely.geometry import box

from planning_validator.schemas import Severity

REQUIRED_COLUMNS = ["reference", "name", "organisation", "geometry"]
OPTIONAL_COLUMNS = ["start-date", "end-date", "documentation-url"]
KNOWN_COLUMNS = REQUIRED_COLUMNS + OPTIONAL_COLUMNS

ORGANISATION_PATTERN = r"local-authority:[A-Z0-9]+"  # local-authority:DEMO
DATE_PATTERN = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"  # YYYY-MM-DD
URL_SCHEMES = ("http", "https")
GEOMETRY_TYPES = ("Polygon", "MultiPolygon")

# min longitude, min latitude, max longitude, max latitude
ENGLAND_BOUNDS = box(-6.5, 49.8, 2.0, 55.9)

ISSUE_SEVERITY = {
    # whole file: raised as InvalidFileError and stop the check
    "empty_file": Severity.ERROR,
    "invalid_encoding": Severity.ERROR,
    "malformed_csv": Severity.ERROR,
    "missing_column": Severity.ERROR,
    # columns
    "unexpected_column": Severity.WARNING,
    # rows
    "missing_value": Severity.ERROR,
    "duplicate_reference": Severity.ERROR,
    "invalid_organisation": Severity.ERROR,
    "invalid_geometry": Severity.ERROR,
    "outside_bounds": Severity.ERROR,
    "invalid_date": Severity.ERROR,
    "invalid_wkt": Severity.ERROR,
    "end_before_start": Severity.ERROR,
    "invalid_url": Severity.ERROR,
}
