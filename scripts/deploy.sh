#!/bin/sh
# Build and start the stack, wait until every container is healthy, then run connectivity checks.
# Usage (from WSL or Linux):  sh scripts/deploy.sh [--no-build]
cd "$(dirname "$0")/.." || exit 1

if [ "$1" = "--no-build" ]; then
  docker compose up -d
else
  docker compose up -d --build
fi || { echo "compose up failed"; exit 1; }

echo "== waiting for containers to become healthy (max 20 min)"
i=0
while [ $i -lt 120 ]; do
  bad=$(docker compose ps --format '{{.Name}} {{.Health}}' | grep -v ' healthy' | wc -l)
  [ "$bad" -eq 0 ] && break
  i=$((i + 1)); sleep 10
done
docker compose ps --format 'table {{.Name}}\t{{.State}}\t{{.Health}}'

echo "== model warm-up (embedder / reranker / guardrails; first run downloads several GB)"
j=0
while [ $j -lt 90 ]; do
  n=$(docker compose logs backend 2>&1 | grep -c "warmup: embedder")
  [ "$n" -ge 1 ] && break
  j=$((j + 1)); sleep 10
done
docker compose logs backend 2>&1 | grep -E "warmup:" | cut -c1-160

echo "== /health/deps"
wget -q -O- http://localhost:8000/health/deps; echo
echo "== frontend"
wget -q --spider http://localhost:3002/ && echo "frontend reachable"
