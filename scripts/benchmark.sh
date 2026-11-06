#!/usr/bin/env bash
# Benchmarks repository indexing time, query latency (cold vs. cached), and
# optionally backend process memory usage, against a running AI Software
# Engineer backend.
#
# Usage: scripts/benchmark.sh <github-repo-url> [api-base-url] [backend-pid]
# backend-pid is optional and only needed to measure memory usage - without
# it the backend process may not be local or its PID may not be known, so
# memory sampling is skipped rather than guessed.
set -euo pipefail

REPO_URL="${1:?Usage: scripts/benchmark.sh <github-repo-url> [api-base-url] [backend-pid]}"
API_BASE="${2:-http://localhost:8000}"
BACKEND_PID="${3:-}"
NAME="benchmark-$(date +%s)"

elapsed() {
  python -c "print(f'{$2 - $1:.2f}')"
}

# Resident memory of the backend process, in MB. Prints nothing (rather
# than failing) when no PID was given or the platform's sampling command
# is unavailable, since memory measurement is a best-effort addition, not
# a requirement for the rest of the benchmark to run.
sample_memory_mb() {
  local pid="$1"
  [[ -z "$pid" ]] && return 0
  if command -v powershell >/dev/null 2>&1; then
    powershell -Command "(Get-Process -Id $pid -ErrorAction SilentlyContinue).WorkingSet64 / 1MB" 2>/dev/null \
      | python -c "import sys; v=sys.stdin.read().strip(); print(f'{float(v):.1f}' if v else '')" 2>/dev/null
  elif command -v ps >/dev/null 2>&1; then
    ps -o rss= -p "$pid" 2>/dev/null | awk '{printf "%.1f", $1 / 1024}'
  fi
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

MEMORY_BEFORE=$(sample_memory_mb "$BACKEND_PID")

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

MEMORY_AFTER=$(sample_memory_mb "$BACKEND_PID")
if [[ -n "$MEMORY_BEFORE" && -n "$MEMORY_AFTER" ]]; then
  echo "Backend memory: ${MEMORY_BEFORE}MB -> ${MEMORY_AFTER}MB (+$(python -c "print(f'{$MEMORY_AFTER - $MEMORY_BEFORE:.1f}')")MB for this repository)"
elif [[ -n "$BACKEND_PID" ]]; then
  echo "Backend memory: could not sample process $BACKEND_PID (no powershell or ps available)"
else
  echo "Backend memory: skipped (no backend-pid argument given)"
fi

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
