#!/usr/bin/env bash
set -euo pipefail

cd /opt/ecochain

: "${IMAGE_TAG:?IMAGE_TAG must be set}"

podman-compose --env-file .env.production -f docker-compose.yml pull
podman-compose --env-file .env.production -f docker-compose.yml up -d --remove-orphans
podman-compose --env-file .env.production -f docker-compose.yml ps
