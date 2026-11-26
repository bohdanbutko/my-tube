#!/usr/bin/env bash
# Generates the TypeScript types of the services from their OpenAPI files (backend/<service>/openapi.json) into
# src/api/<service>/schema.d.ts. With --check nothing is written and the exit code says whether the files are current.
set -euo pipefail
cd "$(dirname "$0")/.."

check=false
[ "${1:-}" = "--check" ] && check=true

# The folder of the service in backend/ and the folder of its client in src/api/ (the names differ: video_uploading).
for entry in auth:auth video_uploading:video-uploading video_catalog:video-catalog user:user; do
  service="${entry%%:*}"
  spec="$PWD/../../backend/$service/openapi.json"
  out="$PWD/src/api/${entry##*:}/schema.d.ts" # absolute: pnpm --dir below changes the folder
  mkdir -p "$(dirname "$out")"
  target="$out"
  if $check; then target="$(mktemp)"; fi

  pnpm --dir tools/openapi exec openapi-typescript "$spec" -o "$target" >/dev/null

  if $check; then
    if ! cmp -s "$out" "$target"; then
      rm -f "$target"
      echo "${out#"$PWD"/} is out of date: run \`mise run generate\` (and \`mise run openapi\` in backend/$service if the API changed)" >&2
      exit 1
    fi
    rm -f "$target"
  fi
done
