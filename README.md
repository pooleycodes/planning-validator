# Conservation area checker

Checks conservation area CSV files against the specification. Publishers upload a file through a GOV.UK-styled page or the API; the file is checked in the background and the results are shown as a summary and a list of issues.

## How to run

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.13 if you don't have it.

    make setup     # install dependencies from uv.lock
    make run       # start the service on http://127.0.0.1:8050
    make test      # run the tests with coverage
    make check     # lint, format check and tests (what CI runs)

- Web interface: http://127.0.0.1:8050
- API documentation: http://127.0.0.1:8050/docs
- Example API use:

      curl -i -F "file=@tests/fixtures/conservation-area-sample.csv" http://127.0.0.1:8050/checks
      curl http://127.0.0.1:8050/checks/<id>

Checks are stored in `checks.db` (set `DATABASE_PATH` to change it). The table is created on startup.


## Design

| Module | Responsibility |
|---|---|
| `main.py` | HTTP only: API routes, page routes, static files |
| `tasks.py` | Creates a check, runs it in the background, reads the CSV |
| `pipeline.py` | The dataset validation |
| `spec.py` | The dataset rules as data: columns, formats, bounds, issue severities |
| `schemas.py` | Pydantic models for checks, issues and summaries |
| `database.py` | SQLite storage |

**Flow:** `POST /checks` (or the upload form) saves a pending check and schedules a background task, returning `202` with a `Location` header straight away. The task reads the CSV and runs the pipeline:

    read CSV → check columns → normalise rows → check each row → summarise

Each field check takes a row and returns a list of issues. Severity is looked up by issue type in `spec.py`, so it is set in one place.

## Response body

`GET /checks/{id}` returns:

| Field | Description |
|---|---|
| `id` | The check's ID |
| `status` | `pending`, `processing`, `complete` or `failed` |
| `created_at` | When the file was submitted |
| `completed_at` | When the check finished; `null` until then |
| `summary` | Row and issue counts; `null` unless `complete` |
| `issues` | Problems found in the file; empty if there are none |
| `error` | A generic message if the service itself failed; otherwise `null` |

Each issue has a `row` (the header is row 1), a `field`, a `type` (for example `invalid_date`), a `severity` (`error` or `warning`) and a `message`. A row is invalid if it has at least one error.

`complete` means the file was checked, even if it has errors. `failed` means it couldn't be checked: either the file itself is unreadable or missing required columns (the reasons are in `issues`), or the service failed (`error` is set).

Example (shortened):

    {
      "id": "7335445f-…",
      "status": "complete",
      "created_at": "2026-12-15T16:03:31Z",
      "completed_at": "2026-12-15T16:03:31Z",
      "summary": {"total_rows": 12, "valid_rows": 3, "invalid_rows": 9, "errors": 10, "warnings": 1},
      "issues": [
        {"row": 6, "field": "reference", "type": "duplicate_reference", "severity": "error",
         "message": "The reference 'CA02' is already used on row 3"}
      ],
      "error": null
    }

## Trade-offs

- **In-process background tasks and SQLite** instead of a queue and a database server. Proportionate for this brief, but a restart loses checks that are still running, and SQLite allows one write at a time.
- **The web form calls the same functions as the API, not the API over HTTP.** It avoids the service calling itself and keeps the form working without JavaScript. If the frontend became a separate service, it would call the API.
- **Rows are checked one at a time in plain Python.** Clear and fast enough for files of thousands of rows; for very large files I'd measure first, then consider streaming.
- **No upload size or type limit** (see production).

## Assumptions

- The header is row 1, so the first record is row 2. Row numbers assume one line per record.
- Column names must match exactly. Missing optional columns are treated as empty; unknown columns are warnings and ignored.
- Values are trimmed of surrounding spaces before checking.
- Dates must be strictly `YYYY-MM-DD` and real dates. Start and end dates are optional; they're only compared when both are valid.
- Geometry must be WKT `POLYGON` or `MULTIPOLYGON`, valid, and in longitude, latitude order within a bounding box around England (edges included). The box is approximate and includes parts of Wales and Scotland.


## Testing

Run with `make test`, or `make check` for lint and tests together. CI runs `make check` on every push and pull request.

**Unit tests** (`tests/unit/`) make up most of the suite. They call the rules directly with small inline rows, with no app or database:
- each field check (reference, name, organisation, dates, URL, geometry), using `pytest.mark.parametrize` to cover edge cases such as UK-format dates, 30 February, leap days, self-intersecting polygons and swapped latitude/longitude
- column checks: all missing required columns are reported together; unexpected columns are warnings
- normalising rows, counting invalid rows, and duplicate references across rows
- reading the file: empty, not UTF-8, malformed, and Excel's byte-order mark

**Regression test:** runs the brief's sample file through the whole pipeline and checks the summary and every expected issue, so any change to a rule that alters the result fails.

**Integration tests** (`tests/integration/`) use FastAPI's `TestClient`, with a fresh temporary SQLite database for each test:
- three fixture files uploaded through the API end to end: a clean file (complete, no issues), the brief's sample (complete, with row errors) and a file missing required columns (failed, reasons in `issues`)
- the API contract: `202` with a `Location` header, `404` for an unknown check, `422` for a missing file
- an unexpected exception gives `failed` with a generic `error` and no issues

### Not tested
- **HTML pages:** checked manually, including keyboard navigation. They call the same functions as the API, which are tested. Next I'd add page tests with `TestClient` and a Playwright suite with axe accessibility checks.
- **Asynchronous timing:** `TestClient` runs background tasks before returning, so the tests show the lifecycle works but not that the response arrives before processing finishes. The results page's "checking" state isn't exercised.
- **Concurrency and load:** for example, many simultaneous uploads against SQLite.



## Before production

1. **Don't lose checks.** Store uploads durably (for example S3), and hand work to a separate worker through a queue (for example SQS, with Celery or a similar worker), with retries using a limit, backoff and jitter. Add a sweep that fails checks stuck in processing.
2. **Database:** managed Postgres with a connection pool and migrations (Alembic). Only `database.py` changes.
3. **Uploads:** enforce a size limit at the proxy and in the app, reject non-CSV files (413 and 415), and consider malware scanning.
4. **Security:** authentication so publishers only see their own checks, and rate limiting.
5. **Operations:** run as a container behind a load balancer, with health checks, structured logs including the check ID, metrics and alerts.
6. **Data:** a retention policy for checks and uploads.
7. **Rules:** check geometry against the real boundary of England or the local authority.
8. **Frontend:** automated page and accessibility tests, and an accessibility audit.