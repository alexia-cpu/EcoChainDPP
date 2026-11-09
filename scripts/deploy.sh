#!/usr/bin/env bash
set -e

cd /opt/ecochain
docker compose pull
docker compose up -d --remove-orphans
docker compose ps
