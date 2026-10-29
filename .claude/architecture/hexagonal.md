# Hexagonal architecture

The standard for every Python service. The point is not layers but the direction of dependencies: everything points inward, and the core knows nothing about FastAPI, Postgres, Kafka, or RabbitMQ.

## Service structure

```
backend/<service>/
├── src/<package>/
│   ├── domain/          # aggregates, value objects, domain events. No framework dependencies
│   ├── application/     # use cases (commands and queries) and ports — interfaces declared by the core
│   └── adapters/
│       ├── inbound/     # driving: HTTP (FastAPI), Kafka/RabbitMQ consumers, CLI — call use cases
│       └── outbound/    # driven: Postgres repositories, Kafka publishing, S3 storage, RabbitMQ — implement ports
└── tests/
    ├── unit/            # domain and application, with in-memory port implementations
    └── integration/     # adapters against real dependencies in containers
```

## Rules

- **Dependency rule:** `domain` imports nothing from `application` or `adapters`; `application` imports nothing from `adapters`. Enforced by an import linter; a violation fails CI.
- **The core declares the ports.** Interfaces for outbound dependencies (repositories, event publishing, storage, job queue) live in `application`; implementations live in `adapters/outbound`.
- **Inbound adapters are equal:** an HTTP endpoint and a broker consumer call the same use cases.
- **In tests**, outbound adapters are replaced with in-memory port implementations.
- **Domain depth varies.** `video_catalog` uses full tactical DDD and event sourcing, and its structure is the classic DDD layering of decision 0038 (`domain`, `application`, `infrastructure`, `presentation`, with the read side apart from the write side), not the `adapters/` structure described here. Thin services (`auth`, `user`) have the same structure but a thin domain layer, without ceremony.

## Example

```python
# application — port and use case
class VideoRepository(Protocol):
    def load(self, video_id: VideoId) -> Video: ...
    def save(self, video: Video) -> None: ...

class MarkVideoReady:
    def __init__(self, repo: VideoRepository): self.repo = repo
    def __call__(self, video_id: VideoId, renditions: list[Rendition]) -> None:
        video = self.repo.load(video_id)
        video.mark_ready(renditions)   # invariants live inside the aggregate
        self.repo.save(video)

# adapters/outbound — PostgresVideoRepository; InMemoryVideoRepository in tests
# adapters/inbound  — a Kafka consumer calls MarkVideoReady on VideoReady
```
