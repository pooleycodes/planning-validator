from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class CheckStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETE = "complete"
    FAILED = "failed"


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class Issue(BaseModel):
    row: int
    field: str
    type: str
    severity: Severity
    message: str


class Summary(BaseModel):
    total_rows: int
    valid_rows: int
    invalid_rows: int
    errors: int
    warnings: int


class Check(BaseModel):
    id: str
    status: CheckStatus
    created_at: datetime
    completed_at: datetime | None = None
    summary: Summary | None = None
    issues: list[Issue] = []
    error: str | None = None


class CheckCreated(BaseModel):
    id: str
    status: CheckStatus
