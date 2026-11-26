# shellcheck shell=bash
# Helpers of the acceptance tests of the cluster (they run against the cluster that `mise run cluster:install` made).

CONTEXT=kind-my-tube
NAMESPACE=my-tube

k() { kubectl --context "$CONTEXT" --namespace "$NAMESPACE" "$@"; }

# until_true <seconds> <description> <command...>: waits for the command to succeed, fails the test when it does not.
until_true() {
  local seconds=$1 description=$2
  shift 2
  local deadline=$((SECONDS + seconds))
  until "$@" >/dev/null 2>&1; do
    if [ "$SECONDS" -ge "$deadline" ]; then
      echo "FAILED: $description (not within $seconds s)" >&2
      return 1
    fi
    sleep 2
  done
  echo "ok: $description"
}

# The addresses the Service sends traffic to (the pods that are ready).
ready_addresses() { k get endpoints "$1" -o jsonpath='{.subsets[*].addresses[*].ip}'; }
has_ready_addresses() { [ -n "$(ready_addresses "$1")" ]; }
has_no_ready_addresses() { [ -z "$(ready_addresses "$1")" ]; }
