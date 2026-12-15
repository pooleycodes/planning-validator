import csv
import io
import logging

from fastapi import BackgroundTasks

from planning_validator import database
from planning_validator.pipeline import InvalidFileError, Row, run_pipeline
from planning_validator.schemas import Check, CheckStatus, Issue, Severity

logger = logging.getLogger(__name__)


def submit_check(content: bytes, background_tasks: BackgroundTasks) -> Check:
    check = database.create_check()
    background_tasks.add_task(run_check, check.id, content)
    return check


def run_check(check_id: str, content: bytes) -> None:
    database.update_check(check_id, CheckStatus.PROCESSING)
    try:
        columns, rows = read_csv(content)
        # Main business logic now
        summary, issues = run_pipeline(columns, rows)
    except InvalidFileError as exc:
        database.update_check(check_id, CheckStatus.FAILED, issues=exc.issues)
    except Exception:
        logger.exception("Check %s failed unexpectedly", check_id)
        database.update_check(
            check_id, CheckStatus.FAILED, error="Something went wrong while running the pipeline"
        )
    else:
        database.update_check(check_id, CheckStatus.COMPLETE, summary=summary, issues=issues)


def read_csv(content: bytes) -> tuple[list[str], list[Row]]:
    """Turn uploaded bytes into (columns, rows). Raises InvalidFileError if unreadable."""
    if not content.strip():
        raise InvalidFileError([file_issue("empty_file", "The file is empty")])
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        return list(reader.fieldnames or []), list(reader)
    except UnicodeDecodeError as exc:
        raise InvalidFileError(
            [file_issue("invalid_encoding", "The file must be UTF-8 encoded")]
        ) from exc
    except csv.Error as exc:
        raise InvalidFileError(
            [file_issue("malformed_csv", "The file could not be read as a CSV")]
        ) from exc


def file_issue(issue_type: str, message: str) -> Issue:
    return Issue(row=1, field="file", type=issue_type, severity=Severity.ERROR, message=message)
