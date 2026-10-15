import json
from pathlib import Path


def load_schemas(directory: Path) -> dict[str, str]:
    """The Avro schemas of a service (`schemas/*.avsc`) by their full record names, e.g. mytube.auth.UserRegistered."""
    schemas = {}
    for path in sorted(directory.glob("*.avsc")):
        text = path.read_text()
        schema = json.loads(text)
        schemas[".".join(filter(None, [schema.get("namespace"), schema["name"]]))] = text
    return schemas
