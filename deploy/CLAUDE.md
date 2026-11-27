# deploy

What puts the application in a Kubernetes cluster (epic E12, decision 0043). Principles are in `.claude/` (`architecture/cloud-ready.md`); this file holds only what is specific to `deploy`.

## Status

E12-S1 to E12-S7 are done: the local cluster (`kind`), one Helm chart for all the services and a file of values for each, the infrastructure (Postgres by CloudNativePG, Kafka by Strimzi, the registry, RabbitMQ, the storage, the mail server), the observability stack, and the configuration as ConfigMaps and Secrets. `mise run cluster:install` does everything in order; all 7 e2e scenarios pass against the cluster.

## What is here

| Path                     | What                                                                                         |
| ------------------------ | -------------------------------------------------------------------------------------------- |
| `chart/`                 | the chart `service`: one release is one service, run as several workloads (Deployments)      |
| `services/<service>.yaml` | the values of a service: the image, the configuration, the Secrets it reads, its workloads    |
| `values-local.yaml`      | what the local cluster adds to every service (the HTTP workloads are published as NodePort)  |
| `infra/`                 | the chart of the infrastructure: Postgres and Kafka (custom resources), the registry, RabbitMQ, the storage, Mailpit |
| `observability/`         | the chart of the observability stack; its configuration files are those of `infra/` (made ConfigMaps by `cluster:observability`) |
| `tests/`                 | the acceptance tests of the running cluster (`mise run cluster:test`): they break things and look at what happens |
| `tools/check.sh`         | the checks CI runs: `helm lint --strict`, and what every rendered workload must have         |

The cluster itself is made by `mise run cluster:up` (config in `infra/k8s/kind.yml`).

## Run and test

From the root of the repository:

```sh
mise run cluster:up        # the cluster my-tube (kind), idempotent
mise run cluster:secrets   # the Secrets, made from the .env at the root and the signing key of auth
mise run cluster:infra     # the operators of Postgres and Kafka, then the infrastructure chart
mise run cluster:topics    # the Kafka topics of infra/kafka/topics.yml, as KafkaTopic resources
mise run cluster:observability # the collector, Tempo, Loki, Prometheus, Grafana (after the buckets exist)
mise run cluster:images    # build the images with Compose and load them into the cluster (or name services)
mise run cluster:deploy    # helm upgrade --install of every service (or name services); the migrations run first
mise run cluster:install   # all of the above in order, with the buckets and the schemas (stop the Compose stack first)
mise run cluster:test       # the acceptance tests of the running cluster (E12-S5: the probes, E12-S6: the workers, E12-S7: the topic ACLs)
mise run check deploy      # helm lint and the rules of the rendered objects (changes nothing)
```

## Local specifics

- **Kafka has users** (E12-S7, decision 0043): a workload that uses it says what it writes and reads in the `kafka` values of its service, and the chart makes its `KafkaUser` and puts the login in its environment (`common` 0.10.0 reads it).

- **A worker without a port has a liveness probe too** when its values have `heartbeatFile`: the probe passes while the file was touched in the last minute (the outbox publishers do it on every round). `tools/check.sh` fails an `outbox-publisher` without it.
- **A service is one release.** `service` is the name; the HTTP workload (`http`) is called after it (`auth`), another one `<service>-<workload>` (`auth-outbox-publisher`). The Service of an HTTP workload has the name Compose gave the container, so the addresses in the configuration (`http://auth:8000`) are the same in both.
- **The configuration** of a workload is a ConfigMap (the values of the service and of the workload), and the Secrets named in `secrets` are read as a whole (every key is a variable). A Secret is never in a file of the repository: `cluster:secrets` makes it from the `.env`. A change of a ConfigMap restarts the pods of the service (a checksum in the template).
- **The migrations** are a Job that Helm runs before the new version (a hook, the image of the service, `alembic upgrade head`); a service without a database says `migrate: {enabled: false}`.
- **The image** of a service is `my-tube/<service>:<the start of the id of the image>`: a new build is a new tag, so Helm rolls the pods out, and the same build changes nothing.
- **The ports** of the services on the host are those of Compose (8000..8006), by the node ports of `values-local.yaml`; the web client and the e2e tests do not know which of the two they talk to. Stop the Compose stack before using them.
