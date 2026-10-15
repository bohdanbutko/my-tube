"""pytest plugins with the real infrastructure of the integration tests (containers through testcontainers).

Needs the extra `testing` (`mytube-common[testing]`). A project switches a plugin on in its top-level conftest:

    pytest_plugins = ["mytube_common.testing.postgres", "mytube_common.testing.kafka"]
"""
