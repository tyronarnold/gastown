#!/usr/bin/env bash
# Stop FinAlly (macOS / Linux).
#
# Stops and removes the "finally" container if it exists. The "finally-data"
# volume is NOT removed, so the database persists. Safe to run repeatedly.
set -euo pipefail

CONTAINER="finally"
VOLUME="finally-data"

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: docker is not installed or not on PATH." >&2
  exit 1
fi

if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
  docker stop "$CONTAINER" >/dev/null 2>&1 || true
  docker rm "$CONTAINER" >/dev/null
  echo "FinAlly stopped. Data is kept in the ${VOLUME} volume."
else
  echo "FinAlly is not running."
fi
