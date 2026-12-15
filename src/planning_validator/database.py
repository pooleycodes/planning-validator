import json
import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from planning_validator.schemas import Check, CheckStatus, Issue, Summary


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    connection = sqlite3.connect(os.environ.get("DATABASE_PATH", "checks.db"))
    connection.row_factory = sqlite3.Row
    try:
        with connection:  # commits on success, rolls back on error
            yield connection
    finally:
        connection.close()


def init_db() -> None:
    with _connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS checks (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                completed_at TEXT,
                summary TEXT,
                issues TEXT NOT NULL DEFAULT '[]',
                error TEXT
            )
            """
        )


def create_check() -> Check:
    check = Check(id=str(uuid.uuid4()), status=CheckStatus.PENDING, created_at=datetime.now(UTC))
    with _connect() as connection:
        connection.execute(
            "INSERT INTO checks (id, status, created_at) VALUES (?, ?, ?)",
            (check.id, check.status, check.created_at.isoformat()),
        )
    return check


def get_check(check_id: str) -> Check | None:
    with _connect() as connection:
        row = connection.execute("SELECT * FROM checks WHERE id = ?", (check_id,)).fetchone()
    if row is None:
        return None
    return Check(
        id=row["id"],
        status=row["status"],
        created_at=row["created_at"],
        completed_at=row["completed_at"],
        summary=Summary.model_validate_json(row["summary"]) if row["summary"] else None,
        issues=[Issue.model_validate(issue) for issue in json.loads(row["issues"])],
        error=row["error"],
    )


def update_check(
    check_id: str,
    status: CheckStatus,
    summary: Summary | None = None,
    issues: list[Issue] | None = None,
    error: str | None = None,
) -> None:
    finished = status in (CheckStatus.COMPLETE, CheckStatus.FAILED)
    with _connect() as connection:
        connection.execute(
            """
            UPDATE checks
            SET status = ?, completed_at = ?, summary = ?, issues = ?, error = ?
            WHERE id = ?
            """,
            (
                status,
                datetime.now(UTC).isoformat() if finished else None,
                summary.model_dump_json() if summary else None,
                json.dumps([issue.model_dump(mode="json") for issue in issues or []]),
                error,
                check_id,
            ),
        )
