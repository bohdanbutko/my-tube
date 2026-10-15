import json
from pathlib import Path

from mytube_common.kafka import load_schemas


def test_the_schemas_of_a_folder_are_found_by_their_full_record_names(tmp_path: Path):
    schema = {"type": "record", "name": "UserRegistered", "namespace": "mytube.auth", "fields": []}
    (tmp_path / "UserRegistered.avsc").write_text(json.dumps(schema))
    (tmp_path / "notes.txt").write_text("not a schema")

    assert {name: json.loads(text) for name, text in load_schemas(tmp_path).items()} == {
        "mytube.auth.UserRegistered": schema
    }
