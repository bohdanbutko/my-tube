# 0043. Kubernetes (P6): kind, Helm, and ready-made charts for the infrastructure

**Status:** accepted · **Date:** 2026-11-26

## Context

P6 moves the finished application into a local cluster (E12). The cluster, the way the manifests are written, and the way the infrastructure (Postgres, Kafka, RabbitMQ, the observability stack) gets there have to be chosen. The project copies the practice of real projects, and the target cloud is GCP (`architecture/cloud-ready.md`).

## Options

- **The cluster:** kind (nodes are Docker containers), minikube (a VM or a container with many add-ons), k3d (k3s in Docker).
- **The manifests:** plain YAML, Kustomize (a base and patches, no templates, part of `kubectl`), Helm (templates and a file of values, a package manager with many ready-made charts).
- **The infrastructure:** our own manifests for every component, or the charts and operators that real projects use (Strimzi for Kafka, CloudNativePG for Postgres, `kube-prometheus-stack` for metrics).

## Decision

- **kind**, one node (`infra/k8s/kind.yml`), made by `mise run cluster:up` and deleted by `mise run cluster:down`. It is light, is what CI uses, and takes an image from the local Docker with `kind load`. `kind`, `kubectl`, and `helm` are pinned in `mise.toml`.
- **Helm for our own services:** one chart for all of them, and a file of values for each service (and for each environment: `values-local.yaml` now, a GCP one later), not seven charts that differ in a few lines.
- **Ready-made charts and operators for the infrastructure**, as real projects do; we do not write the manifests of Kafka by hand. The choice of each chart is checked when its story starts (the ecosystem moves, and some charts changed owner or became paid).
- **Kustomize is not used**: the difference between the environments is in the values, and a second tool for it would only add to what has to be learned.

## How the infrastructure came out (E12-S3)

- **Postgres: CloudNativePG** (the operator), one `Cluster` of one instance with a role and a database for each service (the `Database` resource and `managed.roles`, the passwords are Secrets). The Compose stack has one Postgres for each service; seven would not fit in the memory of the machine (about 8 GB for Docker), and in a cloud the instances are Cloud SQL's business.
- **Kafka: Strimzi** (the operator), one node that is broker and controller (KRaft). The topics are `KafkaTopic` resources made from the same `infra/kafka/topics.yml` as in Compose (`mise run cluster:topics`). Strimzi 1.3.1 runs Kafka 4.2.1, Compose 4.3.1. The entity operator also gives `KafkaUser` for the ACLs of E12-S7.
- **Schema Registry, RabbitMQ, the storage (RustFS), Mailpit: our own small chart** (`deploy/infra`): there is no maintained operator or official chart of the right size for them (the chart of RabbitMQ most used came from a vendor that moved its images behind a paywall in 2025), and each is one StatefulSet or Deployment.
- **The buckets and the schemas** are made by the same tasks as for Compose (`storage-buckets`, `schemas-register`) through the ports the kind node publishes on the host (9000, 8081).
- **The observability stack** (`deploy/observability`, a release of its own: Loki and Tempo stop without their buckets, so it comes after them) runs the same images with the same configuration files as Compose; `mise run cluster:observability` makes the files ConfigMaps, so there is one source. Only the receiver of the logs of the collector differs: it reads the log files of the pods (`deploy/observability/collector-logs.yml`, put in place of the Docker one with `yq`), and the container of a workload is named after it, so its logs have the same name in Loki as in Compose. Grafana needs 640 MB (it was killed at 320).

## The access to the topics (E12-S7)

- **Every process is a user of Kafka.** The listener asks for SCRAM-SHA-512 and the authorizer of Strimzi (`simple`) refuses what no ACL allows, so a new topic is closed to everybody until a user is given it. A workload that uses Kafka says so in the values of its service (`kafka: {write: [...]}` for a publisher, `kafka: {group: ..., read: [...]}` for a consumer), and the chart makes its `KafkaUser` with the ACLs and puts the login in its environment: the rights are next to the service that needs them, not in a list that nobody reads. A consumer also gets the right to write the dead-letter topic of each topic it reads, and every producer the right of an idempotent write.
- **The services do not know of it.** `common` 0.10.0 builds its Kafka clients with `kafka.client_config`, which adds `KAFKA_SECURITY_PROTOCOL`, `KAFKA_SASL_MECHANISM`, `KAFKA_SASL_USERNAME`, and `KAFKA_SASL_PASSWORD` from the environment when they are set (Compose sets none).
- **The result** for `password-resets`: only `auth-outbox-publisher` writes it, only `notification-consumer` reads it; `mise run cluster:test acl.py` tries it from inside the cluster (a user that is not named is refused, a client without a login reads nothing). The test message of the allowed write lands in the topic, and its consumer sends it to `password-resets.dlq` as the poison it is.
- The registry and the exporter of the lag are users too (`schema-registry`, `kafka-exporter`).

## Consequences

- Helm is one more tool, and its templates are harder to read than plain YAML. The price is a skill that real projects ask for.
- In production Postgres and Kafka are usually managed services (Cloud SQL, Managed Kafka); in the cluster they stand in for them, so the services see only a connection string, as they do now.
- Secrets in the cluster come from Kubernetes Secrets first (E12-S4); a secret manager is a step for the cloud.
