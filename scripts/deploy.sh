#!/usr/bin/env bash
set -euo pipefail

cd /opt/ecochain

: "${IMAGE_TAG:?IMAGE_TAG must be set}"

# Bring the checkout to the exact commit the images were built from (IMAGE_TAG is its SHA),
# so docker-compose.yml always matches the images. Then re-run the updated copy of this
# script, so changes to it apply in this same deploy.
if [ -z "${ECOCHAIN_CODE_UPDATED:-}" ]; then
  if ! git diff --quiet || ! git diff --cached --quiet; then
    echo "Local changes in /opt/ecochain; refusing to update. Look at: git -C /opt/ecochain status" >&2
    exit 1
  fi
  git fetch --quiet origin
  git checkout --quiet --detach "$IMAGE_TAG"
  ECOCHAIN_CODE_UPDATED=1 exec bash scripts/deploy.sh "$@"
fi

podman-compose --env-file .env.production -f docker-compose.yml pull
podman-compose --env-file .env.production -f docker-compose.yml up -d --remove-orphans
podman-compose --env-file .env.production -f docker-compose.yml ps
