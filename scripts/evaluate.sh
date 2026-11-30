#!/usr/bin/env bash
# Evaluates the chat/ask feature against a fixed set of question/answer cases,
# spanning code explanation, debugging, architecture analysis, and dependency
# awareness. Requires a running backend with a reachable inference provider
# (e.g. Ollama) - this exercises the real model, so it is a manual/operational
# check, not part of the automated pytest suite.
#
# Usage: scripts/evaluate.sh [api-base-url]
set -euo pipefail

API_BASE="${1:-http://localhost:8000}"
PASS=0
FAIL=0

register_and_index() {
  local repo_url="$1"
  local name="eval-$(basename "$repo_url")-$$"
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
    echo "Could not index $repo_url for evaluation" >&2
    exit 1
  fi
  echo "$repo_id"
}

# category | question | expected keyword (case-insensitive) | expected citation path substring
run_case() {
  local repo_id="$1" category="$2" question="$3" expected_keyword="$4" expected_path="$5"

  local response answer citation_paths
  response=$(curl -s -X POST "$API_BASE/repositories/$repo_id/ask" \
    -H "Content-Type: application/json" \
    -d "$(python -c "import json, sys; print(json.dumps({'message': sys.argv[1]}))" "$question")" \
    -m 180)
  answer=$(echo "$response" | python -c "import sys, json; print(json.load(sys.stdin).get('answer', ''))")
  citation_paths=$(echo "$response" | python -c "
import sys, json
body = json.load(sys.stdin)
print(' '.join(c['path'] for c in body.get('citations', [])))
")

  local keyword_ok=0 path_ok=0
  if echo "$answer" | grep -qi "$expected_keyword"; then keyword_ok=1; fi
  if echo "$citation_paths" | grep -q "$expected_path"; then path_ok=1; fi

  if [[ "$keyword_ok" == 1 && "$path_ok" == 1 ]]; then
    echo "PASS [$category] $question"
    PASS=$((PASS + 1))
  else
    echo "FAIL [$category] $question"
    echo "  expected keyword '$expected_keyword' in answer: $keyword_ok"
    echo "  expected citation containing '$expected_path': $path_ok"
    echo "  answer: $answer"
    FAIL=$((FAIL + 1))
  fi
}

echo "== Indexing evaluation repositories =="
REQUESTS_ID=$(register_and_index "https://github.com/psf/requests")
FASTAPI_ID=$(register_and_index "https://github.com/fastapi/fastapi")

cleanup() {
  curl -s -o /dev/null -X DELETE "$API_BASE/repositories/$REQUESTS_ID" || true
  curl -s -o /dev/null -X DELETE "$API_BASE/repositories/$FASTAPI_ID" || true
}
trap cleanup EXIT

echo "== Running evaluation cases =="
run_case "$REQUESTS_ID" "code explanation" \
  "What does the Session class do?" \
  "connection" "sessions.py"

run_case "$REQUESTS_ID" "debugging" \
  "What does the raise_for_status method do?" \
  "HTTPError" "models.py"

run_case "$FASTAPI_ID" "architecture analysis" \
  "What does the analyze_param function do?" \
  "annotation" "dependencies/utils.py"

run_case "$FASTAPI_ID" "change planning / dependency awareness" \
  "How does dependency injection work in this codebase?" \
  "Depends" "dependencies/utils.py"

echo "== Results: $PASS passed, $FAIL failed =="
[[ "$FAIL" -eq 0 ]]
