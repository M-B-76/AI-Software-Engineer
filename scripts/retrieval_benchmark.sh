#!/usr/bin/env bash
# Evaluates raw retrieval quality (the /query endpoint, no LLM involved)
# against a small, representative benchmark of natural-language questions
# and the repository-relative path each question's top evidence is expected
# to come from. Reports recall@5 (expected path appears anywhere in the top
# 5 results) and mean reciprocal rank across all cases, against two real
# repositories (requests, fastapi).
#
# This is a manual/operational check against live-cloned repositories, not
# part of the automated pytest suite - it measures ranking quality on real
# code rather than synthetic fixtures.
#
# Usage: scripts/retrieval_benchmark.sh [api-base-url]
set -euo pipefail

API_BASE="${1:-http://localhost:8000}"
TOTAL=0
HITS=0
RECIPROCAL_RANK_SUM="0"

register_and_index() {
  local repo_url="$1"
  local name="bench-$(basename "$repo_url")-$$"
  local repo_id
  repo_id=$(curl -s -X POST "$API_BASE/repositories" \
    -H "Content-Type: application/json" \
    -d "{\"name\":\"$name\",\"source_url\":\"$repo_url\"}" \
    | python -c "import sys, json; print(json.load(sys.stdin)['id'])")

  curl -s -o /dev/null -X POST "$API_BASE/repositories/$repo_id/index" \
    -H "Content-Type: application/json" -d '{"ref":"default"}'

  local status="queued"
  while [[ "$status" != "ready" && "$status" != "failed" ]]; do
    sleep 1
    status=$(curl -s "$API_BASE/repositories/$repo_id/index" \
      | python -c "import sys, json; print(json.load(sys.stdin)['status'])")
  done
  if [[ "$status" == "failed" ]]; then
    echo "Could not index $repo_url for benchmarking" >&2
    exit 1
  fi
  echo "$repo_id"
}

# repo_id | query | expected path substring
run_case() {
  local repo_id="$1" query="$2" expected_path="$3"

  local response rank
  response=$(curl -s -X POST "$API_BASE/repositories/$repo_id/query" \
    -H "Content-Type: application/json" \
    -d "$(python -c "import json, sys; print(json.dumps({'query': sys.argv[1], 'limit': 5}))" "$query")")
  rank=$(echo "$response" | python -c "
import sys, json
body = json.load(sys.stdin)
expected = sys.argv[1]
for index, item in enumerate(body.get('evidence', []), start=1):
    if expected in item['path']:
        print(index)
        break
else:
    print(0)
" "$expected_path")

  TOTAL=$((TOTAL + 1))
  if [[ "$rank" -gt 0 ]]; then
    HITS=$((HITS + 1))
    RECIPROCAL_RANK_SUM=$(python -c "print($RECIPROCAL_RANK_SUM + 1.0 / $rank)")
    echo "HIT  (rank $rank) \"$query\" -> $expected_path"
  else
    echo "MISS (not in top 5) \"$query\" -> $expected_path"
  fi
}

echo "== Indexing benchmark repositories =="
REQUESTS_ID=$(register_and_index "https://github.com/psf/requests")
FASTAPI_ID=$(register_and_index "https://github.com/fastapi/fastapi")

cleanup() {
  curl -s -o /dev/null -X DELETE "$API_BASE/repositories/$REQUESTS_ID" || true
  curl -s -o /dev/null -X DELETE "$API_BASE/repositories/$FASTAPI_ID" || true
}
trap cleanup EXIT

echo "== Running benchmark cases =="
run_case "$REQUESTS_ID" "How does the Session class send a request" "sessions.py"
run_case "$REQUESTS_ID" "raise an exception for a bad HTTP status code" "models.py"
run_case "$REQUESTS_ID" "parse cookies from a response" "cookies.py"
run_case "$REQUESTS_ID" "retry adapter for HTTP connections" "adapters.py"
run_case "$REQUESTS_ID" "how are redirects resolved" "sessions.py"

run_case "$FASTAPI_ID" "how does dependency injection work" "dependencies/utils.py"
run_case "$FASTAPI_ID" "analyze a function parameter annotation" "dependencies/utils.py"
run_case "$FASTAPI_ID" "define a path operation route" "routing.py"
run_case "$FASTAPI_ID" "validate request data with pydantic models" "routing.py"
run_case "$FASTAPI_ID" "OAuth2 password bearer security scheme" "security"

MEAN_RECIPROCAL_RANK=$(python -c "print(round($RECIPROCAL_RANK_SUM / $TOTAL, 3))")
RECALL_AT_5=$(python -c "print(round($HITS / $TOTAL, 3))")

echo "== Results: $HITS/$TOTAL hits, recall@5=$RECALL_AT_5, MRR=$MEAN_RECIPROCAL_RANK =="
