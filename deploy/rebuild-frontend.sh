#!/bin/sh
# Run as the deployment owner after UI changes are ready. No DB restart.
set -eu
cd "$(dirname "$0")/.."
export COMPOSE_DISABLE_ENV_FILE=1
env_file=${SCHEDULER_RUNTIME_ENV:-$HOME/.config/semester-scheduler/runtime.env}
# The host resolver works even when DNS inside a build container is unavailable.
registry_ip=$(getent ahostsv4 registry.npmjs.org | awk 'NR == 1 {print $1}')
if [ -n "$registry_ip" ]; then
    set -- --add-host "registry.npmjs.org:$registry_ip"
else
    set --
fi
docker build "$@" -t semester-scheduler-frontend ./frontend
docker compose --env-file "$env_file" up -d --no-build --no-deps --wait frontend
curl --noproxy '*' -fsS http://127.0.0.1:18640/api/health
