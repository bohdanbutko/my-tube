# Cloud-ready

The project does not use a cloud: everything runs locally in Docker Compose. But services are designed from the start so that moving to Kubernetes (and, if desired, a cloud) requires no code rewrites.

## Principles

- **Configuration only through environment variables.** No hard-coded addresses, keys, or paths.
- **One service — one container** with its own Dockerfile. Workers and consumers can run as separate processes from the same image.
- **Stateless services.** All state lives in Postgres, the object storage, and the brokers, so any instance can be restarted or scaled.
- **Storage through an S3-compatible outbound adapter.** Moving from RustFS to cloud S3-compatible storage is a configuration change.
- **Health and readiness endpoints** on every HTTP service; workers have an equivalent liveness check.
- **Restart by itself.** In Compose every long-running service has `restart: unless-stopped` (only the migrations, which run once and exit, have `no`); `infra.yml` checks it. A part that Prometheus scrapes and that is down raises the alert `TargetDown`. In the cluster the pods restart by themselves.
- **Logs to stdout**, structured, never to files.
- **Graceful shutdown:** on SIGTERM a service stops taking new work, finishes the current work, and exits. Especially important for Kafka consumers and transcoding workers.

## Kubernetes

Phase P6 (decision 0043: kind, Helm): moving the finished application into a local cluster (kind, k3d, or minikube) — manifests or Helm charts, ConfigMaps and Secrets, probes based on health endpoints, worker scaling, Kafka ACLs. Details are in `backlog.md`, epic E12.

## Target cloud — GCP

The stack moves over without changing technologies:

| Local                   | GCP                                                                   |
| ----------------------- | --------------------------------------------------------------------- |
| Kubernetes (kind)       | GKE                                                                   |
| Postgres                | Cloud SQL                                                             |
| Kafka + Schema Registry | Managed Service for Apache Kafka (supports the Schema Registry API)   |
| RustFS                  | Cloud Storage                                                         |
| Grafana stack           | Google Cloud Observability (OTel Collector → Telemetry API over OTLP) |
| RabbitMQ                | inside the GKE cluster — GCP has no managed equivalent                |

**What changes for GCP** is the values, not the chart: a `values-gcp.yaml` next to `values-local.yaml` (the services get the addresses of Cloud SQL and the managed Kafka instead of the ones of the cluster, no NodePort), and the infrastructure chart is not installed. The local cluster has the same shape (one Postgres, one Kafka, users with ACLs), so what the services see is a connection string and a login either way.

**Cloud Storage and S3:** Cloud Storage supports an S3-compatible XML API with HMAC keys, but compatibility is not complete. When moving to GCP, verify presigned URLs and every other operation in use, and write a dedicated adapter if needed.
