#!/bin/sh
set -u
errors=0

version_at_least() {
  awk -v actual="$1" -v required="$2" 'BEGIN {
    split(actual, a, ".")
    split(required, r, ".")
    if (a[1] + 0 > r[1] + 0 || (a[1] + 0 == r[1] + 0 && a[2] + 0 >= r[2] + 0)) exit 0
    exit 1
  }'
}

fail() {
  printf 'ERROR: %s\n  Fix: %s\n' "$1" "$2"
  errors=$((errors + 1))
}

if ! command -v docker >/dev/null 2>&1; then
  fail "Docker CLI not found." "Install Docker Desktop (or Docker Engine) and ensure docker is on PATH."
else
  docker_version=$(docker version --format '{{.Client.Version}}' 2>/dev/null || true)
  compose_version=$(docker compose version --short 2>/dev/null || true)
  if [ -z "$docker_version" ]; then
    fail "Docker daemon is unavailable." "Start Docker Desktop or the Docker service."
  else
    printf 'Docker: %s\n' "$docker_version"
    if ! version_at_least "$docker_version" "24.0"; then
      fail "Docker 24.0 or newer is required (found $docker_version)." "Update Docker Desktop or Docker Engine."
    fi
  fi
  if [ -z "$compose_version" ]; then
    fail "Docker Compose v2 is unavailable." "Install/enable the Docker Compose plugin."
  else
    printf 'Compose: %s\n' "$compose_version"
    if ! version_at_least "$compose_version" "2.20"; then
      fail "Docker Compose 2.20 or newer is required (found $compose_version)." "Update Docker Desktop or the Docker Compose plugin."
    fi
  fi
  memory_bytes=$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)
  if [ "$memory_bytes" -gt 0 ] && [ "$memory_bytes" -lt 8589934592 ]; then
    printf 'WARN: Docker has less than 8 GiB allocated. Fix: Docker Desktop > Settings > Resources > Memory; allocate at least 8 GiB.\n'
  elif [ "$memory_bytes" -gt 0 ]; then
    printf 'Docker memory: %s GiB\n' "$((memory_bytes / 1073741824))"
  else
    fail "Could not read the Docker memory allocation." "Start Docker and check that your user can run 'docker info'."
  fi
fi

port_in_use() {
  port=$1
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1
  elif command -v ss >/dev/null 2>&1; then
    ss -ltn "( sport = :$port )" 2>/dev/null | grep -q LISTEN
  elif command -v netstat >/dev/null 2>&1; then
    netstat -an 2>/dev/null | grep -E "(\.|:)$port[[:space:]]" | grep -q LISTEN
  else
    return 2
  fi
}

for port in 3000 8000 8080 8025 9000 9001 5433 6379; do
  port_in_use "$port"
  port_status=$?
  if [ "$port_status" -eq 0 ]; then
    fail "Port $port is already in use." "Stop the process using port $port, or change the corresponding host port in infra/docker-compose.yml."
  elif [ "$port_status" -eq 2 ]; then
    fail "Cannot check whether port $port is available." "Install lsof, ss, or netstat, then run make doctor again."
  else
    printf 'Port %s: free\n' "$port"
  fi
done

if [ "$errors" -gt 0 ]; then
  printf '\nDoctor found %s blocking issue(s).\n' "$errors"
  exit 1
fi
printf '\nDoctor checks passed.\n'
