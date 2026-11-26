# shellcheck shell=bash
# Shared by the tasks of the local cluster (decision 0043).

# shellcheck disable=SC2034 # used by the tasks that source this file
CLUSTER=my-tube
# shellcheck disable=SC2034
NAMESPACE=my-tube

# The operators of the infrastructure (their charts are pinned: the ecosystem moves).
# shellcheck disable=SC2034
CNPG_CHART_VERSION=0.29.2 # CloudNativePG, Postgres
# shellcheck disable=SC2034
STRIMZI_CHART_VERSION=1.3.1 # Strimzi, Kafka

# The services of the cluster: one file of values for each in deploy/services/.
service_names() {
  local file
  for file in deploy/services/*.yaml; do
    basename "$file" .yaml
  done
}

# The tag of the image of a service in the cluster: the start of the id of the image Compose built. A new build is a
# new tag, so Helm rolls the pods out; the same build changes nothing.
image_tag() {
  local id
  id=$(docker image inspect --format '{{.Id}}' "my-tube-$1")
  id=${id#sha256:}
  echo "${id:0:12}"
}
