import pytest

from planning_validator.pipeline import InvalidFileError
from planning_validator.tasks import read_csv


@pytest.mark.parametrize(
    ("content", "issue_type"),
    [
        (b"", "empty_file"),
        (b"   \n", "empty_file"),
        ("reference,name\n".encode("utf-16"), "invalid_encoding"),
        (b"reference,geometry\nCA01," + b"x" * 200_000 + b"\n", "malformed_csv"),
    ],
)
def test_unreadable_file_raises_one_file_issue(content, issue_type):
    with pytest.raises(InvalidFileError) as exc:
        read_csv(content)

    assert [(i.field, i.type) for i in exc.value.issues] == [("file", issue_type)]


def test_byte_order_mark_is_removed_from_first_column():
    columns, rows = read_csv("\ufeffreference,name\nCA01,Market Square\n".encode())

    assert columns == ["reference", "name"]
    assert rows == [{"reference": "CA01", "name": "Market Square"}]


def test_header_only_file_has_columns_and_no_rows():
    columns, rows = read_csv(b"reference,name\n")

    assert columns == ["reference", "name"]
    assert rows == []
