---
paths:
  - "src/mytube_common/testing/**"
---

# Test plugins for services

`mytube_common.testing` holds pytest plugins with real infrastructure in containers: `postgres` (fixture `postgres_url`) and `kafka` (fixtures `kafka_stack`, with Kafka and Schema Registry, and `topic`). A service installs `mytube-common[testing]` in its dev group and switches a plugin on in its top-level `tests/conftest.py`: `pytest_plugins = ["mytube_common.testing.postgres"]`. The tests of `common` use the same plugins.
