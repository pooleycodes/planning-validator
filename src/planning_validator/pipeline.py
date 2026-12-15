from planning_validator.schemas import Issue, Summary
from planning_validator.spec import ISSUE_SEVERITY, KNOWN_COLUMNS, REQUIRED_COLUMNS

Row = dict[str, str | None]


class InvalidFileError(Exception):
    """The file can't continue through the pipeline to be checked. The issues will explain why."""

    def __init__(self, issues: list[Issue]):
        super().__init__(issues[0].message)
        self.issues = issues


# ---------- Orchestration ----------


def run_pipeline(columns: list[str], rows: list[Row]) -> tuple[Summary, list[Issue]]:
    issues = check_columns(columns)
    summary = Summary(
        total_rows=len(rows),
        valid_rows=len(rows),
        invalid_rows=0,
        errors=0,
        warnings=len(issues),
    )
    return summary, issues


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


# ---------- Summary and helpers ----------


def make_issue(row: int, field: str, issue_type: str, message: str) -> Issue:
    return Issue(row=row, field=field, type=issue_type, severity=ISSUE_SEVERITY[issue_type], message=message)
