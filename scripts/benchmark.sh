#!/usr/bin/env bash
# Benchmarks repository indexing time and query latency (cold vs. cached)
# against a running AI Software Engineer backend.
#
# Usage: scripts/benchmark.sh <github-repo-url> [api-base-url]
set -euo pipefail

REPO_URL="${1:?Usage: scripts/benchmark.sh <github-repo-url> [api-base-url]}"
API_BASE="${2:-http://localhost:8000}"
NAME="benchmark-$(date +%s)"

elapsed() {
  python -c "print(f'{$2 - $1:.2f}')"
}

echo "== Registering $REPO_URL =="
REPO_ID=$(curl -s -X POST "$API_BASE/repositories" \
  -H "Content-Type: application/json" \
  -d "{\"name\":\"$NAME\",\"source_url\":\"$REPO_URL\"}" \
  | python -c "import sys, json; print(json.load(sys.stdin)['id'])")
echo "Repository ID: $REPO_ID"

cleanup() {
  curl -s -o /dev/null -X DELETE "$API_BASE/repositories/$REPO_ID"
}
trap cleanup EXIT

echo "== Indexing =="
START=$(date +%s.%N)
curl -s -o /dev/null -X POST "$API_BASE/repositories/$REPO_ID/index" \
  -H "Content-Type: application/json" -d '{"ref":"default"}'

STATUS="queued"
while [[ "$STATUS" != "ready" && "$STATUS" != "failed" ]]; do
  sleep 1
  STATUS=$(curl -s "$API_BASE/repositories/$REPO_ID/index" \
    | python -c "import sys, json; print(json.load(sys.stdin)['status'])")
done
END=$(date +%s.%N)

if [[ "$STATUS" == "failed" ]]; then
  echo "Indexing failed:"
  curl -s "$API_BASE/repositories/$REPO_ID/index" | python -m json.tool
  exit 1
fi
echo "Indexing took $(elapsed "$START" "$END")s"

echo "== Repository stats =="
curl -s "$API_BASE/repositories/$REPO_ID/stats" | python -m json.tool

echo "== Query latency, cold (first query rebuilds the chunk/embedding index) =="
START=$(date +%s.%N)
curl -s -o /dev/null -X POST "$API_BASE/repositories/$REPO_ID/query" \
  -H "Content-Type: application/json" -d '{"query":"main entry point","limit":5}'
END=$(date +%s.%N)
echo "Cold query: $(elapsed "$START" "$END")s"

echo "== Query latency, cached (reuses the same repository's retriever) =="
START=$(date +%s.%N)
curl -s -o /dev/null -X POST "$API_BASE/repositories/$REPO_ID/query" \
  -H "Content-Type: application/json" -d '{"query":"error handling","limit":5}'
END=$(date +%s.%N)
echo "Cached query: $(elapsed "$START" "$END")s"

echo "== Done (benchmark repository removed) =="
