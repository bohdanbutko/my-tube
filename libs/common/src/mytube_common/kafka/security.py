import os
from collections.abc import Mapping
from typing import Any

# What the environment of a process may say about how it logs in to Kafka. A broker without authentication (Compose, the
# tests) needs none of it; the cluster has users with ACLs (E12-S7), and every process has the user of its own.
PROTOCOL = "KAFKA_SECURITY_PROTOCOL"
MECHANISM = "KAFKA_SASL_MECHANISM"
USERNAME = "KAFKA_SASL_USERNAME"
PASSWORD = "KAFKA_SASL_PASSWORD"


def client_config(
    bootstrap_servers: str, settings: Mapping[str, Any] | None = None, environ: Mapping[str, str] | None = None
) -> dict[str, Any]:
    """The configuration of a Kafka client (a producer or a consumer): the servers, the `settings` of the caller, and
    the login of the environment when it has one. A protocol that needs a login without the whole login is a mistake
    of the deployment, and it stops the process here, not as an error of authentication a minute later."""
    environ = os.environ if environ is None else environ
    config: dict[str, Any] = {"bootstrap.servers": bootstrap_servers, **(settings or {})}
    protocol = environ.get(PROTOCOL)
    if not protocol:
        return config
    config["security.protocol"] = protocol
    if protocol.startswith("SASL"):
        for name, key in ((MECHANISM, "sasl.mechanism"), (USERNAME, "sasl.username"), (PASSWORD, "sasl.password")):
            if not environ.get(name):
                raise ValueError(f"{PROTOCOL}={protocol} needs {name}")
            config[key] = environ[name]
    return config
