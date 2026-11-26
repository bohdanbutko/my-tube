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

## Consequences

- Helm is one more tool, and its templates are harder to read than plain YAML. The price is a skill that real projects ask for.
- In production Postgres and Kafka are usually managed services (Cloud SQL, Managed Kafka); in the cluster they stand in for them, so the services see only a connection string, as they do now.
- Secrets in the cluster come from Kubernetes Secrets first (E12-S4); a secret manager is a step for the cloud.
