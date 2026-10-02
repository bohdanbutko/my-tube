# 0015. Cloud-ready now, Kubernetes later, GCP as the target cloud

**Status:** accepted · **Date:** 2026-10-02

## Context

The project does not need a cloud to run, but deployment and Kubernetes are frequent requirements in job postings. There is already prior experience with AWS.

## Options

- Local only, with cloud-ready principles.
- Local Kubernetes (kind, k3d, minikube).
- A real cloud. The expensive parts are managed Kafka and RabbitMQ, plus video egress traffic.

## Decision

Cloud-ready principles from the start. Local Kubernetes in phase P6, once the application is finished. GCP is the target cloud for later. Ansible is not used: there are no servers to configure.

## Consequences

- Env configuration, one container per service, stateless services, health checks, graceful shutdown, and logs to stdout — from day one.
- The stack moves to GCP without changing technologies. RabbitMQ runs inside the cluster in GCP, since there is no managed equivalent.
- Cloud Storage's S3 compatibility is incomplete and must be verified during the move.
- Local GCP emulators are not needed: the stack uses portable technologies (Kafka, Postgres, MinIO).
