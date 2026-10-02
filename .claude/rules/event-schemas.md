---
paths:
  - "backend/*/schemas/**"
---

# Avro schemas for integration events

- Schemas live in the publishing service and are registered by it in Schema Registry.
- Compatibility mode is `FULL_TRANSITIVE`. Only adding and removing fields with default values is allowed.
- Not allowed: renaming a field, changing its type, adding or removing a field without a default value. A breaking change means a new event type, not a new version of the old one.
- The schema namespace is `ytclone.<service>`. Subjects follow TopicRecordNameStrategy.
- The event name matches the glossary and the topic table.
- A new event or topic requires updating the table in `.claude/architecture/event-driven.md`.

More: `.claude/architecture/event-contracts.md`.
