import csv
import io
import logging

from fastapi import BackgroundTasks

from planning_validator import database
from planning_validator.pipeline import InvalidFileError, Row, make_issue, run_pipeline
from planning_validator.schemas import Check, CheckStatus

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
        # For errors that mean the pipeline should not proceed
        database.update_check(check_id, CheckStatus.FAILED, issues=exc.issues)
    except Exception:
        logger.exception("Check %s failed unexpectedly", check_id)
        database.update_check(
            check_id,
            CheckStatus.FAILED,
            error="Something went wrong while checking the file. Try again later.",
        )
    else:
        logger.info("Check %s completed sucessfully", check_id)
        database.update_check(check_id, CheckStatus.COMPLETE, summary=summary, issues=issues)


def read_csv(content: bytes) -> tuple[list[str], list[Row]]:
    """Turn uploaded bytes into (columns, rows). Raises InvalidFileError if unreadable."""
    if not content.strip():
        raise InvalidFileError([make_issue(1, "file", "empty_file", "The file is empty")])
    try:
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        return list(reader.fieldnames or []), list(reader)
    except UnicodeDecodeError as exc:
        raise InvalidFileError([make_issue(1, "file", "invalid_encoding", "The file must be UTF-8 encoded")]) from exc
    except csv.Error as exc:
        raise InvalidFileError([make_issue(1, "file", "malformed_csv", "The file could not be read as a CSV")]) from exc
