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
