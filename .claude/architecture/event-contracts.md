# Event contracts

A contract is a formal description of an integration event's shape plus the rules for changing it. For HTTP the contract is OpenAPI; for Kafka events it is a schema in Schema Registry.

## Decisions

- **Schema Registry** (Confluent) is the single registry of integration event schemas. Schemas are written in **Avro**.
- **The publisher owns its schemas.** Schema files live in the service that publishes the event, in a folder named after the topic (`backend/auth/schemas/identity-events/UserRegistered.avsc`), and are registered by an explicit step: `mise run schemas-register` walks `backend/*/schemas/<topic>/*.avsc` (the folder is the topic, so the subject `<topic>-<full record name>` is known) and the registry rejects an incompatible version (0032). There is no shared contracts folder — this matches the "services as separate repositories" model.
- **Messages carry a schema id**, not the schema itself. Consumers fetch the schema from the registry by id.
- **Subject naming strategy — TopicRecordNameStrategy:** `<topic>-<fully qualified Avro record name>`, for example `video-processing-mytube.video_processing.VideoReady`, where `mytube.video_processing` is the schema namespace. The envelope attribute `type` (header `ce_type`) is the same fully qualified name, so a consumer picks its handler by it. This allows several event types in one topic, with compatibility checked per type.
- **Consumers** use only the fields they need (tolerant reader) and never import publisher code.

## Compatibility: `FULL_TRANSITIVE`

The registry default is `BACKWARD`; it must be changed.

- The publisher changes a schema before consumers are updated, independently, so old consumers must read new messages (forward).
- Through replay, new consumers read old messages (backward).
- `FULL_TRANSITIVE` requires both directions against all previous versions. So a field that once had no default can never be removed (a reader of the first version would need it): deprecate it with a default and stop filling it, or make a new event type.

In practice:

| Change                                 | Allowed |
| -------------------------------------- | ------- |
| Add a field with a default value       | yes     |
| Remove a field with a default value    | yes     |
| Add a field without a default value    | no      |
| Remove a field without a default value | no      |
| Rename a field                         | no      |
| Change a field's type                  | no      |

A breaking change means a new event type, not a new version of the old one.

## Verification

Every new schema version is checked for compatibility through the registry API in CI before deployment. A breaking change fails the build (E11-S5):

- **In a pull request** the `smoke` job of `infra.yml` starts Schema Registry (`FULL_TRANSITIVE`), registers the schemas of the base commit **with every earlier committed version of them** (`SCHEMAS_HISTORY_REPO=base SCHEMAS_ROOT=base/backend mise run schemas-register`; a version that the registry refuses is skipped, it was refused when it was written too), because `FULL_TRANSITIVE` checks a version against all the earlier ones and an empty registry knows none, then those of the branch. The registry refuses a version that breaks the earlier ones, `schemas-register` prints `REJECTED` with the reason and fails, and so does the job.
- **The rules are tests** (`libs/common/tests/integration/kafka/test_schema_compatibility.py`): the changes of the table above are registered against the registry of the test plugin, which is set up like Compose, and each is accepted or refused as the table says.
