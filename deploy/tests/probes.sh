#!/usr/bin/env bash
# E12-S5: a pod of a service whose database is gone is not ready and receives no traffic, and is not killed for it;
# when the database is back it takes traffic again.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

service=auth
pod=$(k get pods -l "app.kubernetes.io/name=$service" -o jsonpath='{.items[0].metadata.name}')
restarts() { k get pod "$pod" -o jsonpath='{.status.containerStatuses[0].restartCount}'; }
before=$(restarts)

until_true 60 "$service has a pod that takes traffic" has_ready_addresses "$service"

# Hibernation stops the Postgres of the cluster (the data stays).
k annotate cluster.postgresql.cnpg.io/postgres cnpg.io/hibernation=on --overwrite >/dev/null
trap 'k annotate cluster.postgresql.cnpg.io/postgres cnpg.io/hibernation=off --overwrite >/dev/null' EXIT

until_true "${WAIT:-240}" "without the database $service takes no traffic" has_no_ready_addresses "$service"
[ "$(restarts)" = "$before" ] || { echo "FAILED: the pod was restarted for a database that is down" >&2; exit 1; }
echo "ok: the pod was not restarted (it is alive, only not ready)"

k annotate cluster.postgresql.cnpg.io/postgres cnpg.io/hibernation=off --overwrite >/dev/null
trap - EXIT
until_true 240 "with the database back $service takes traffic again" has_ready_addresses "$service"
