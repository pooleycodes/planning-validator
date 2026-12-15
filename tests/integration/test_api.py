from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent.parent / "fixtures"


def upload(client, content: bytes):
    return client.post("/checks", files={"file": ("data.csv", content, "text/csv")})


def get_check(client, response):
    return client.get(response.headers["location"]).json()


def test_post_returns_202_with_id_and_location(client, sample_csv):
    response = upload(client, sample_csv)

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "pending"
    assert response.headers["location"] == f"/checks/{body['id']}"


def test_check_is_complete_after_background_task_runs(client, sample_csv):
    body = get_check(client, upload(client, sample_csv))

    assert body["status"] == "complete"
    assert body["summary"]["total_rows"] == 12
    assert body["completed_at"] is not None
    assert body["error"] is None


# File problems the publisher can fix: reported in issues, error stays empty


def test_unreadable_file_fails_with_issue_not_error(client):
    body = get_check(client, upload(client, b""))

    assert body["status"] == "failed"
    assert body["error"] is None
    assert body["summary"] is None
    assert [issue["type"] for issue in body["issues"]] == ["empty_file"]


# Application failures: generic message in error, no issues


def test_unexpected_error_fails_with_generic_error(client, sample_csv, monkeypatch):
    def broken(columns, rows):
        raise RuntimeError("boom")

    monkeypatch.setattr("planning_validator.tasks.run_pipeline", broken)

    body = get_check(client, upload(client, sample_csv))

    assert body["status"] == "failed"
    assert body["error"].startswith("Something went wrong")
    assert body["issues"] == []


def test_unknown_check_returns_404(client):
    assert client.get("/checks/does-not-exist").status_code == 404


def test_missing_file_returns_422(client):
    assert client.post("/checks").status_code == 422


# A missing column stops the check: reported in issues, error stays empty


def test_missing_columns_fail_with_issues_not_error(client):
    body = get_check(client, upload(client, b"reference,name\nCA01,Market Square\n"))

    assert body["status"] == "failed"
    assert body["error"] is None
    assert body["summary"] is None
    assert {issue["field"] for issue in body["issues"]} == {"organisation", "geometry"}


# ---------- Fixture files, end to end ----------


@pytest.mark.parametrize(
    ("filename", "status", "summary", "issue_types"),
    [
        ("pass.csv", "complete", {"total_rows": 3, "valid_rows": 3, "errors": 0, "warnings": 0}, set()),
        (
            "conservation-area-sample.csv",
            "complete",
            {"total_rows": 12, "valid_rows": 3, "errors": 10, "warnings": 1},
            {
                "unexpected_column",
                "missing_value",
                "duplicate_reference",
                "invalid_organisation",
                "invalid_geometry",
                "outside_bounds",
                "invalid_date",
                "end_before_start",
                "invalid_url",
            },
        ),
        ("missing-columns.csv", "failed", None, {"missing_column"}),
    ],
    ids=["clean-file", "row-errors", "missing-columns"],
)
def test_fixture_files_end_to_end(client, filename, status, summary, issue_types):
    content = (FIXTURES / filename).read_bytes()

    body = get_check(client, upload(client, content))

    assert body["status"] == status
    assert body["error"] is None
    if summary is None:
        assert body["summary"] is None
    else:
        assert {key: body["summary"][key] for key in summary} == summary
    assert {issue["type"] for issue in body["issues"]} == issue_types
