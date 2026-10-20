import json
from pathlib import Path

import pytest

from mytube_common.kafka import load_schemas


def test_the_schemas_of_a_folder_are_found_by_their_full_record_names(tmp_path: Path):
    schema = {"type": "record", "name": "UserRegistered", "namespace": "mytube.auth", "fields": []}
    (tmp_path / "UserRegistered.avsc").write_text(json.dumps(schema))
    (tmp_path / "notes.txt").write_text("not a schema")

    assert {name: json.loads(text) for name, text in load_schemas(tmp_path).items()} == {
        "mytube.auth.UserRegistered": schema
    }


def write_schema(directory: Path, name: str) -> dict:
    schema = {"type": "record", "name": name, "namespace": "mytube.auth", "fields": []}
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.avsc").write_text(json.dumps(schema))
    return schema


def test_the_schemas_in_the_folders_of_the_topics_are_found_too(tmp_path: Path):
    registered = write_schema(tmp_path / "identity-events", "UserRegistered")
    reset = write_schema(tmp_path / "password-resets", "PasswordResetRequested")

    schemas = load_schemas(tmp_path)

    assert {name: json.loads(text) for name, text in schemas.items()} == {
        "mytube.auth.UserRegistered": registered,
        "mytube.auth.PasswordResetRequested": reset,
    }


def test_a_record_in_two_folders_is_an_error_instead_of_one_silently_winning(tmp_path: Path):
    write_schema(tmp_path / "identity-events", "UserRegistered")
    write_schema(tmp_path / "other-events", "UserRegistered")

    with pytest.raises(ValueError, match="mytube.auth.UserRegistered"):
        load_schemas(tmp_path)
