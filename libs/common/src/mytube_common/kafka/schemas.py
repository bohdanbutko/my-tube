import json
from pathlib import Path


def load_schemas(directory: Path) -> dict[str, str]:
    """The Avro schemas under `directory` (`*.avsc`, also in the folders of the topics) by their full record names,
    e.g. mytube.auth.UserRegistered. A record belongs to one topic, so the same name twice is an error."""
    schemas: dict[str, str] = {}
    for path in sorted(directory.rglob("*.avsc")):
        text = path.read_text()
        schema = json.loads(text)
        name = ".".join(filter(None, [schema.get("namespace"), schema["name"]]))
        if name in schemas:
            raise ValueError(f"the record {name} is defined twice (second time in {path})")
        schemas[name] = text
    return schemas
