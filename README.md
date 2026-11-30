# AI Software Engineer

[![CI](https://github.com/M-B-76/AI-Software-Engineer/actions/workflows/ci.yml/badge.svg)](https://github.com/M-B-76/AI-Software-Engineer/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Repository intelligence and AI-assisted software engineering platform. Point it at a public git repository and it clones, parses, and indexes the codebase. It then builds a knowledge graph of files, symbols, and dependencies, and exposes a hybrid retrieval layer and an LLM-backed chat interface grounded in the real source.

- **Backend**: FastAPI (Python 3.11+), in-memory snapshots, and a SQLite-backed repository/job registry.
- **Frontend**: React + Vite + TypeScript.
- **LLM inference**: Ollama (default model `qwen2.5:7b`), via a pluggable `InferenceProvider`. It runs fully locally, with no API keys.

## Features

- **Index any public git repository** in the background, with job history, cancellation, and incremental re-indexing.
- **Parse code into symbols and dependencies**: real AST parsing for Python, heuristic parsing for JavaScript/TypeScript and Go.
- **Hybrid search** that blends semantic, exact-match, symbol, and dependency signals, and shows *why* each result ranked where it did.
- **Interactive knowledge graph** of files, symbols, and dependencies, linked to the source explorer.
- **Source explorer** with a file tree, search, syntax highlighting, and symbol/dependency navigation.
- **Grounded chat**: answers cite the actual source, say so when the evidence is insufficient, and flag citations the model wasn't given.

## Quickstart

Prerequisites: **Python 3.11+**, **Node.js 20+**, and **git** on your `PATH`. For chat, also install [Ollama](https://ollama.com).

```bash
git clone https://github.com/M-B-76/AI-Software-Engineer.git
cd AI-Software-Engineer
scripts/setup.sh            # creates .venv, installs backend + frontend deps (use Git Bash on Windows)
```

Then start the backend and frontend in two terminals (see below), open `http://localhost:5173`, register a repository URL such as `https://github.com/psf/requests`, then click **Queue indexing**. Once the status is `ready`, you can search, browse, explore the graph, and chat.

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

Serves on `http://localhost:5173` and talks to the backend at `http://localhost:8000` by default. The backend's CORS policy only allows `http://localhost:5173` (set in `api/app.py`). If you serve the frontend from a different origin, add it there.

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

### API overview

Full interactive docs are at `http://localhost:8000/docs` once the backend is running.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `GET` | `/metrics` | Repository counts by status, active jobs, retriever cache size |
| `POST` | `/repositories` | Register a repository (`name`, `source_url`) |
| `GET` | `/repositories` | List repositories |
| `GET` / `DELETE` | `/repositories/{id}` | Get, or delete along with its clone |
| `POST` / `GET` / `DELETE` | `/repositories/{id}/index` | Start, poll, or cancel indexing |
| `GET` | `/repositories/{id}/jobs` | Indexing job history |
| `GET` | `/repositories/{id}/files[/{path}]` | List files, or read one file |
| `GET` | `/repositories/{id}/symbols` · `/dependencies` · `/stats` | Parsed symbols, imports, language stats |
| `POST` | `/repositories/{id}/query` | Hybrid retrieval |
| `GET` | `/repositories/{id}/graph` | Knowledge graph neighborhood |
| `POST` | `/repositories/{id}/ask` | Grounded chat (needs Ollama) |
| `POST` | `/maintenance/cleanup-orphaned-clones` | Remove clone directories with no registered repository |

## Project layout

```
src/ai_software_engineer/
  api/               FastAPI app and routers (repositories, explorer, retrieval, graph, chat, ops)
  repositories/      clone/ingest worker, parsers, dependency resolution, SQLite store
  retrieval/         chunking, embeddings, vector store, hybrid retriever + cache
  knowledge_graph/   graph model and builder
  orchestration/     chat planner, tools, inference provider, citation verification
frontend/src/        React app (dashboard, explorer, graph, chat)
tests/               pytest suite (unit, API, contract, security, integration)
scripts/             setup and live benchmark/evaluation scripts
docs/                decision records and vision diagrams (see docs/README.md)
```

## Deployment status

**Local development is the only supported mode today.** Before considering staging or production, the main things missing are:

- No authentication, authorization, or multi-user isolation - this is a single-tenant local tool.
- No containerization (no Dockerfile / compose setup yet).
- In-memory snapshot and vector store - restarting the backend process re-parses on demand from clone directories; data isn't held anywhere more durable than the local sqlite registry and git clones under `AI_SOFTWARE_ENGINEER_DATA_DIR`.
- No secrets management beyond plain environment variables.
- No monitoring/alerting integration (a `/metrics` JSON snapshot endpoint exists, but nothing scrapes or alerts on it).

None of this blocks running it locally against your own repositories. It just means "deploy this for other people to use" is not yet a solved problem here. Don't expose the backend to an untrusted network; see [SECURITY.md](SECURITY.md).

## Documentation

- [docs/decisions/](docs/decisions/) holds the architecture decision records.
- [docs/](docs/README.md) has the vision diagrams. They describe the full intended platform, much of which isn't built yet.
- [CHANGELOG.md](CHANGELOG.md) has the release notes.

## License

[MIT](LICENSE)
