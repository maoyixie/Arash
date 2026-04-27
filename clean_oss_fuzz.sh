#!/usr/bin/env bash
set -euo pipefail

KEEP_PATTERN='^gcr\.io/oss-fuzz-base/base-runner'   # images to keep
REMOVE_PATTERN='^gcr\.io/oss-fuzz/'                 # oss-fuzz images to remove

echo "Collecting images slated for removal..."

# 1) All oss-fuzz project images (excluding base-runner)
mapfile -t PROJECT_IMAGES < <(
  docker images --format '{{.Repository}}:{{.Tag}} {{.ID}}' |
  awk -v keep="$KEEP_PATTERN" -v rm="$REMOVE_PATTERN" '$1 ~ rm && $1 !~ keep {print $2}'
)

# 2) All dangling images
mapfile -t DANGLING < <(docker images --filter dangling=true -q)

# Merge and deduplicate
IMAGES_TO_DELETE=($(printf '%s\n' "${PROJECT_IMAGES[@]}" "${DANGLING[@]}" | sort -u))

if ((${#IMAGES_TO_DELETE[@]} == 0)); then
  echo "Nothing to delete."
  exit 0
fi

echo "Stopping & removing containers using those images..."
for img in "${IMAGES_TO_DELETE[@]}"; do
  # List all containers using this image (running + stopped)
  mapfile -t CONS < <(docker ps -a --filter "ancestor=$img" -q)
  if ((${#CONS[@]})); then
    docker stop "${CONS[@]}"   >/dev/null 2>&1 || true
    docker rm   "${CONS[@]}"   >/dev/null 2>&1 || true
  fi
done

echo "Removing images..."
docker rmi -f "${IMAGES_TO_DELETE[@]}" || true

echo "Cleanup completed. Kept image: gcr.io/oss-fuzz-base/base-runner"
