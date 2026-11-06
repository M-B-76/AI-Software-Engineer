# AI Software Engineer

Repository intelligence and AI-assisted software engineering platform. Point it at a public git repository and it clones, parses, and indexes the codebase, builds a knowledge graph of files/symbols/dependencies, and exposes a hybrid retrieval layer and an LLM-backed chat interface grounded in the real source.

- **Backend**: FastAPI (Python 3.11+), in-memory snapshots + a SQLite-backed repository/job registry.
- **Frontend**: React + Vite + TypeScript.
- **LLM inference**: Ollama (default model `qwen2.5:7b`), via a pluggable `InferenceProvider`.

## Local development

### Backend

```bash
pip install -e ".[dev]"
python -m uvicorn ai_software_engineer.api.app:app --reload
```

The API serves on `http://localhost:8000` by default. `GET /health` reports liveness; interactive docs are at `/docs`.

Chat (`POST /repositories/{id}/ask`) needs a running [Ollama](https://ollama.com) instance with the configured model pulled (`ollama pull qwen2.5:7b`). Without one, every other feature (indexing, search, the knowledge graph, file browsing) still works - only `/ask` returns a 503.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Serves on `http://localhost:5173` and talks to the backend at `http://localhost:8000` by default.

### Environment variables

| Variable | Default | Used by |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | backend - where to reach Ollama |
| `OLLAMA_MODEL` | `qwen2.5:7b` | backend - which Ollama model to call |
| `AI_SOFTWARE_ENGINEER_DATA_DIR` | `.data` | backend - where repository clones and the sqlite registry are stored |
| `VITE_API_BASE_URL` | `http://localhost:8000` | frontend - which backend to call |

### Tests

```bash
# backend
ruff check src tests
pytest -q

# frontend
cd frontend
npm test
npm run build
```

### Operational scripts

- `scripts/benchmark.sh <repo-url> [api-base-url] [backend-pid]` - indexing time, query latency (cold vs. cached), and (given a backend PID) memory delta.
- `scripts/retrieval_benchmark.sh [api-base-url]` - recall@5 / MRR for a fixed set of queries against the real `requests` and `fastapi` repositories.
- `scripts/evaluate.sh [api-base-url]` - runs a handful of chat questions against real repositories and checks the answer and its citations; needs a reachable inference provider.

All three register and clean up their own temporary repositories.

## Core concepts

- **Repository lifecycle**: register (`POST /repositories`) → index (`POST /repositories/{id}/index`, clones + parses + builds the graph) → query/chat once `status` is `ready`. Indexing runs in the background; poll `GET /repositories/{id}/index` or watch `GET /repositories/{id}/jobs` for history.
- **Retrieval**: `POST /repositories/{id}/query` combines semantic (hash-based embedding, no external model), exact-match, symbol, and dependency signals into one ranked list with a diagnostic breakdown per result.
- **Knowledge graph**: `GET /repositories/{id}/graph` returns a bounded neighborhood (depth + optional entity/relationship filters, capped at 200 nodes) around a focus entity - defaults to the repository root.
- **Chat**: `POST /repositories/{id}/ask` runs the same retrieval signals as tool calls for the LLM, returns an answer with citations into the actual source, and flags the response if the model cites evidence outside what it was given.

See `PROJECT_TODO.md` for the full roadmap, what's implemented vs. not, and the honest caveats on partial implementations (e.g. which languages have a real parser, what the in-memory vector store can't yet scale to).

## Deployment status

**Local development is the only supported mode today.** Before considering staging or production, the roadmap in `PROJECT_TODO.md` identifies what's missing - most importantly:

- No authentication, authorization, or multi-user isolation - this is a single-tenant local tool.
- No containerization (no Dockerfile / compose setup yet).
- In-memory snapshot and vector store - restarting the backend process re-parses on demand from clone directories; data isn't held anywhere more durable than the local sqlite registry and git clones under `AI_SOFTWARE_ENGINEER_DATA_DIR`.
- No secrets management beyond plain environment variables.
- No monitoring/alerting integration (a `/metrics` JSON snapshot endpoint exists, but nothing scrapes or alerts on it).

None of this blocks running it locally against your own repositories - it just means "deploy this for other people to use" is not yet a solved problem here.
