#!/usr/bin/env bash
# Lints the chart with the values of every service and checks what the rendered objects must have (decisions 0020, 0043).
set -euo pipefail
cd "$(dirname "$0")/.."

status=0

# The charts of the infrastructure and of the observability stack render (their custom resources are checked by the
# operators in a cluster), and nothing in them runs without a limit on memory.
for chart in infra observability; do
  helm lint --strict "$chart" >/dev/null || { echo "helm lint failed for $chart" >&2; status=1; }
  bad=$(helm template "$chart" "$chart" | yq 'select(.kind == "Deployment" or .kind == "StatefulSet") | select(.spec.template.spec.containers[0].resources.limits.memory == null) | .metadata.name')
  [ -z "$bad" ] || { echo "$chart: no memory limit on: $bad" >&2; status=1; }
done

for file in services/*.yaml; do
  service=$(basename "$file" .yaml)
  args=(chart -f values-local.yaml -f "$file")
  helm lint --strict "${args[@]}" >/dev/null || { echo "helm lint failed for $service" >&2; status=1; continue; }
  rendered=$(helm template "$service" "${args[@]}")

  # An HTTP workload (one with a port) is alive when /health answers and takes traffic when /ready answers.
  bad=$(echo "$rendered" | yq 'select(.kind == "Deployment") | select(.spec.template.spec.containers[0].ports != null) | select(.spec.template.spec.containers[0].readinessProbe.httpGet.path != "/ready" or .spec.template.spec.containers[0].livenessProbe.httpGet.path != "/health") | .metadata.name')
  [ -z "$bad" ] || { echo "$service: no /ready and /health probes on: $bad" >&2; status=1; }

  # An outbox publisher has no port, so its liveness is the age of its heartbeat file: a hung one gets restarted.
  bad=$(echo "$rendered" | yq 'select(.kind == "Deployment") | select(.metadata.name | test("outbox-publisher$")) | select(.spec.template.spec.containers[0].livenessProbe.exec == null) | .metadata.name')
  [ -z "$bad" ] || { echo "$service: no heartbeat liveness probe on: $bad" >&2; status=1; }

  # Nothing runs without a request for memory (the scheduler cannot place it well) and a limit (one pod cannot take the node).
  bad=$(echo "$rendered" | yq 'select(.kind == "Deployment") | select(.spec.template.spec.containers[0].resources.requests.memory == null or .spec.template.spec.containers[0].resources.limits.memory == null) | .metadata.name')
  [ -z "$bad" ] || { echo "$service: no memory request or limit on: $bad" >&2; status=1; }

  # No password in the manifests: the Secrets come from the cluster, not from the files.
  if echo "$rendered" | grep -Eiq '[a-z_]*(password|secret_key)"?: *"?[^"[:space:]]'; then
    echo "$service: a password or key is written in the manifests" >&2
    status=1
  fi
done
exit $status
