from planning_validator.schemas import Issue, Summary

Row = dict[str, str | None]


class InvalidFileError(Exception):
    """The file can't continue through the pipeline to be checked. The issues will explain why."""

    def __init__(self, issues: list[Issue]):
        super().__init__(issues[0].message)
        self.issues = issues


def run_pipeline(columns: list[str], rows: list[Row]) -> tuple[Summary, list[Issue]]:
    # Placeholder
    summary = Summary(
        total_rows=len(rows), valid_rows=len(rows), invalid_rows=0, errors=0, warnings=0
    )
    return summary, []
