#!/usr/bin/env bash
# Start FinAlly in Docker (macOS / Linux).
#
# Usage: scripts/start_mac.sh [--build] [--no-open]
#   --build     rebuild the image even if it already exists
#   --no-open   do not open the browser once the app is up
#
# Safe to run repeatedly: any existing "finally" container is replaced, and the
# "finally-data" volume (the SQLite database) is kept.
set -euo pipefail

IMAGE="finally"
CONTAINER="finally"
VOLUME="finally-data"
PORT="${FINALLY_PORT:-8000}"
URL="http://localhost:${PORT}"

build=false
open_browser=true
for arg in "$@"; do
  case "$arg" in
    --build) build=true ;;
    --no-open) open_browser=false ;;
    -h | --help)
      sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown option: $arg (use --build, --no-open or --help)" >&2
      exit 2
      ;;
  esac
done

# Run from the project root so .env, .env.example and the Dockerfile resolve.
cd "$(dirname "$0")/.."

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: docker is not installed or not on PATH. Install Docker Desktop: https://www.docker.com/products/docker-desktop/" >&2
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Error: cannot reach the Docker daemon. Start Docker Desktop (or the docker service) and try again." >&2
  exit 1
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example."
  echo "WARNING: OPENROUTER_API_KEY is empty - the AI chat will not work until you set it in .env"
  echo "         (prices, trading and the portfolio work without it)."
fi

if [ "$build" = true ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Building the ${IMAGE} image (this takes a few minutes the first time)..."
  docker build -t "$IMAGE" .
fi

# Replace any existing container (running or stopped); the volume is untouched.
if docker container inspect "$CONTAINER" >/dev/null 2>&1; then
  echo "Replacing existing ${CONTAINER} container..."
  docker stop "$CONTAINER" >/dev/null 2>&1 || true
  docker rm "$CONTAINER" >/dev/null
fi

docker run -d \
  --name "$CONTAINER" \
  -v "${VOLUME}:/app/db" \
  -p "${PORT}:8000" \
  --env-file .env \
  "$IMAGE" >/dev/null

echo -n "Waiting for FinAlly to start"
ready=false
for _ in $(seq 1 30); do
  if curl -fsS "${URL}/api/health" >/dev/null 2>&1; then
    ready=true
    break
  fi
  echo -n "."
  sleep 1
done
echo

if [ "$ready" = true ]; then
  echo "FinAlly is running at ${URL}"
else
  echo "FinAlly was started but is not answering yet at ${URL}"
  echo "Check the logs with: docker logs ${CONTAINER}"
fi
echo "Stop it with: scripts/stop_mac.sh (your data is kept)"

if [ "$open_browser" = true ] && [ "$ready" = true ]; then
  if command -v open >/dev/null 2>&1; then
    open "$URL" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 || true
  fi
fi
