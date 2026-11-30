# Changelog

All notable changes to this project are documented here. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.1.0] - 2026-11-30

First public version.

### Added

- **Repository lifecycle**: register any public git repository, then index it in the background (shallow clone, parse, build the knowledge graph). Includes job history, cancellation, recovery of interrupted jobs on restart, and a SQLite-backed registry.
- **Parsing**: AST-based Python parser; regex-heuristic parsers for JavaScript/TypeScript and Go. Incremental re-indexing reuses symbols for files whose content hash is unchanged. Configurable include/exclude glob patterns.
- **Hybrid retrieval** (`POST /repositories/{id}/query`): semantic (local hash embeddings), exact-match, symbol, and dependency signals, with per-signal score diagnostics and path/language/symbol filters.
- **Knowledge graph** (`GET /repositories/{id}/graph`): bounded neighborhoods with entity/relationship filters, capped at 200 nodes.
- **Grounded chat** (`POST /repositories/{id}/ask`): Ollama-backed (default `qwen2.5:7b`) tool-calling answers with source citations, explicit insufficient-evidence responses, and detection of citations to evidence the model was never given.
- **Web UI** (React + Vite): dashboard with language stats and job history, file tree with search and syntax highlighting, symbol and dependency navigation, interactive force-directed graph, chat workspace, and offline/loading/error states.
- **Operations**: structured JSON logging, audit logging, a global exception handler, `/health`, `/metrics`, rate limiting, clone size limits, orphaned-clone cleanup.
- **Quality**: backend and frontend test suites run in GitHub Actions CI, plus API contract tests, security tests, and retrieval evaluation tests. Operational benchmark and LLM evaluation scripts are in `scripts/`.
