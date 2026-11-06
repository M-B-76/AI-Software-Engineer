import { FormEvent, useEffect, useMemo, useState } from "react";

import {
  askRepository,
  ChatTurn,
  Citation,
  DependencyEntry,
  Evidence,
  createRepository,
  deleteRepository,
  cancelIndexing,
  getGraph,
  getIndexStatus,
  getJobHistory,
  getRepositoryStats,
  GraphNode,
  GraphResponse,
  indexRepository,
  IndexJobRecord,
  listDependencies,
  listFiles,
  listRepositories,
  listSymbols,
  queryRepository,
  readFile,
  Repository,
  RepositoryStats,
  FileContent,
  FileEntry,
  SymbolEntry,
} from "./api";
import {
  ancestorDirectoryPaths,
  buildFileTree,
  collectDirectoryPaths,
  filterFileTree,
  FileTree,
} from "./FileTree";
import { Graph, KIND_COLORS } from "./Graph";
import { highlightLine } from "./highlight";

const GRAPH_ENTITY_KINDS = ["repository", "file", "class", "function", "method", "dependency"];

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
const LARGE_FILE_BYTES = 512 * 1024;

type ChatMessage =
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; citations: Citation[] };

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function App() {
  const [repositoryId, setRepositoryId] = useState("");
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [repositoryName, setRepositoryName] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [ref, setRef] = useState("default");
  const [indexStatus, setIndexStatus] = useState<Repository["status"]>("registered");
  const [query, setQuery] = useState("");
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isRegistering, setIsRegistering] = useState(false);
  const [isIndexing, setIsIndexing] = useState(false);
  const [isCancelling, setIsCancelling] = useState(false);
  const [files, setFiles] = useState<FileEntry[]>([]);
  const [selectedFile, setSelectedFile] = useState<FileContent | null>(null);
  const [highlightedLines, setHighlightedLines] = useState<[number, number] | null>(null);
  const [expandedDirs, setExpandedDirs] = useState<Set<string>>(new Set());
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [isAsking, setIsAsking] = useState(false);
  const [fileFilter, setFileFilter] = useState("");
  const [pendingLargeFile, setPendingLargeFile] = useState<FileEntry | null>(null);
  const [symbols, setSymbols] = useState<SymbolEntry[]>([]);
  const [dependencies, setDependencies] = useState<DependencyEntry[]>([]);
  const [stats, setStats] = useState<RepositoryStats | null>(null);
  const [jobHistory, setJobHistory] = useState<IndexJobRecord[]>([]);
  const [explorerView, setExplorerView] = useState<"tree" | "symbols">("tree");
  const [graphData, setGraphData] = useState<GraphResponse | null>(null);
  const [graphDepth, setGraphDepth] = useState(1);
  const [graphEntityKinds, setGraphEntityKinds] = useState<Set<string>>(new Set(GRAPH_ENTITY_KINDS));
  const [graphFilter, setGraphFilter] = useState("");
  const [isLoadingExplorer, setIsLoadingExplorer] = useState(false);
  const [isOnline, setIsOnline] = useState(() => (typeof navigator === "undefined" ? true : navigator.onLine));

  const fileTree = useMemo(() => buildFileTree(files), [files]);
  const visibleTree = useMemo(
    () => (fileFilter.trim() ? filterFileTree(fileTree, fileFilter.trim()) : fileTree),
    [fileTree, fileFilter],
  );
  const visibleExpandedDirs = useMemo(
    () => (fileFilter.trim() ? new Set(collectDirectoryPaths(visibleTree)) : expandedDirs),
    [fileFilter, visibleTree, expandedDirs],
  );
  const visibleSymbols = useMemo(() => {
    const query = fileFilter.trim().toLowerCase();
    if (!query) return symbols;
    return symbols.filter(
      (symbol) =>
        symbol.qualified_name.toLowerCase().includes(query) ||
        symbol.path.toLowerCase().includes(query),
    );
  }, [symbols, fileFilter]);
  const highlightedLinesHtml = useMemo(() => {
    if (!selectedFile) return [];
    return selectedFile.content.split("\n").map((line) => highlightLine(line, selectedFile.language));
  }, [selectedFile]);
  const selectedFileDependencies = useMemo(
    () => (selectedFile ? dependencies.filter((dependency) => dependency.source === selectedFile.path) : []),
    [dependencies, selectedFile],
  );

  function toggleDir(path: string) {
    setExpandedDirs((current) => {
      const next = new Set(current);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  }

  function openFile(file: FileEntry) {
    if (file.size > LARGE_FILE_BYTES) {
      setPendingLargeFile(file);
      setSelectedFile(null);
      setHighlightedLines(null);
      return;
    }
    setPendingLargeFile(null);
    void readFile(apiBaseUrl, repositoryId, file.path)
      .then((content) => {
        setSelectedFile(content);
        setHighlightedLines(null);
      })
      .catch((requestError) =>
        setError(requestError instanceof Error ? requestError.message : "Could not read file"),
      );
  }

  function loadPendingFileAnyway() {
    if (!pendingLargeFile) return;
    const file = pendingLargeFile;
    setPendingLargeFile(null);
    void readFile(apiBaseUrl, repositoryId, file.path)
      .then((content) => {
        setSelectedFile(content);
        setHighlightedLines(null);
      })
      .catch((requestError) =>
        setError(requestError instanceof Error ? requestError.message : "Could not read file"),
      );
  }

  async function loadRepositories() {
    try {
      setRepositories(await listRepositories(apiBaseUrl));
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not load repositories");
    }
  }

  async function registerRepository(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setIsRegistering(true);
    try {
      const repository = await createRepository(
        apiBaseUrl,
        repositoryName.trim(),
        sourceUrl.trim(),
      );
      setRepositories((current) => [repository, ...current]);
      setRepositoryId(repository.id);
      setIndexStatus(repository.status);
      setRepositoryName("");
      setSourceUrl("");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not register repository");
    } finally {
      setIsRegistering(false);
    }
  }

  async function queueIndexing(event: FormEvent) {
    event.preventDefault();
    if (!repositoryId.trim()) return;
    setError(null);
    setIsIndexing(true);
    try {
      const status = await indexRepository(apiBaseUrl, repositoryId.trim(), ref.trim());
      setIndexStatus(status.status);
      if (status.error) setError(status.error);
      setRepositories((current) =>
        current.map((repository) =>
          repository.id === repositoryId ? { ...repository, status: status.status } : repository,
        ),
      );
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not queue indexing");
    } finally {
      setIsIndexing(false);
    }

  }

  async function cancelIndexingJob() {
    if (!repositoryId.trim()) return;
    setError(null);
    setIsCancelling(true);
    try {
      const status = await cancelIndexing(apiBaseUrl, repositoryId.trim());
      setIndexStatus(status.status);
      if (status.error) setError(status.error);
      setRepositories((current) =>
        current.map((repository) =>
          repository.id === repositoryId ? { ...repository, status: status.status } : repository,
        ),
      );
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not cancel indexing");
    } finally {
      setIsCancelling(false);
    }
  }

  async function removeRepository(repository: Repository) {
    if (!window.confirm(`Remove ${repository.name} and its local clone?`)) return;
    setError(null);
    try {
      await deleteRepository(apiBaseUrl, repository.id);
      setRepositories((current) =>
        current.filter((item) => item.id !== repository.id),
      );
      if (repositoryId === repository.id) {
        setRepositoryId("");
        setEvidence([]);
        setChatMessages([]);
        setIndexStatus("registered");
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not remove repository");
    }
  }

  async function runSearch(searchQuery: string) {
    setError(null);
    setEvidence([]);
    setIsLoading(true);
    try {
      const result = await queryRepository(apiBaseUrl, repositoryId.trim(), searchQuery.trim());
      setEvidence(result.evidence);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Request failed");
    } finally {
      setIsLoading(false);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    await runSearch(query);
  }

  function findReferences(name: string) {
    setQuery(name);
    void runSearch(name);
    document.querySelector(".query-form")?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  useEffect(() => {
    void loadRepositories();
  }, []);

  useEffect(() => {
    function handleOnline() {
      setIsOnline(true);
    }
    function handleOffline() {
      setIsOnline(false);
    }
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, []);

  useEffect(() => {
    if (!repositoryId) return;
    if (indexStatus !== "queued" && indexStatus !== "indexing") return;

    let active = true;
    const poll = async () => {
      try {
        const status = await getIndexStatus(apiBaseUrl, repositoryId);
        if (!active) return;
        setIndexStatus(status.status);
        setRepositories((current) =>
          current.map((repository) =>
            repository.id === repositoryId
              ? { ...repository, status: status.status }
              : repository,
          ),
        );
        if (status.error) setError(status.error);
      } catch {
        if (active) setIndexStatus("registered");
      }
    };
    void poll();
    const interval = window.setInterval(() => void poll(), 1500);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, [repositoryId, indexStatus]);

  async function loadGraph(focus: string | undefined, depth: number, entityKinds: Set<string>) {
    if (!repositoryId.trim()) return;
    try {
      const response = await getGraph(apiBaseUrl, repositoryId.trim(), {
        focus,
        depth,
        entityKinds: entityKinds.size < GRAPH_ENTITY_KINDS.length ? Array.from(entityKinds) : undefined,
      });
      setGraphData(response);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not load the knowledge graph");
    }
  }

  function toggleGraphEntityKind(kind: string) {
    setGraphEntityKinds((current) => {
      const next = new Set(current);
      if (next.has(kind)) next.delete(kind);
      else next.add(kind);
      void loadGraph(graphData?.focus, graphDepth, next);
      return next;
    });
  }

  function changeGraphDepth(depth: number) {
    setGraphDepth(depth);
    void loadGraph(graphData?.focus, depth, graphEntityKinds);
  }

  function filePathFromEntityId(id: string): string | null {
    if (!id.startsWith("file:")) return null;
    const rest = id.slice("file:".length);
    const colonIndex = rest.indexOf(":");
    return colonIndex === -1 ? rest : rest.slice(0, colonIndex);
  }

  function selectGraphNode(node: GraphNode) {
    const path = filePathFromEntityId(node.id);
    if (path) void openSourceAt(path, 1, 1);
    void loadGraph(node.id, graphDepth, graphEntityKinds);
  }

  function viewEvidenceInGraph(item: Evidence) {
    const entityId = item.symbol ? `file:${item.path}:${item.symbol}` : `file:${item.path}`;
    void loadGraph(entityId, graphDepth, graphEntityKinds);
    document.querySelector(".graph-panel")?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  useEffect(() => {
    if (!repositoryId || indexStatus !== "ready") {
      setFiles([]);
      setSymbols([]);
      setDependencies([]);
      setStats(null);
      setSelectedFile(null);
      setHighlightedLines(null);
      setGraphData(null);
      setGraphDepth(1);
      setGraphEntityKinds(new Set(GRAPH_ENTITY_KINDS));
      setGraphFilter("");
      return;
    }
    let active = true;
    setIsLoadingExplorer(true);
    const requests = [
      listFiles(apiBaseUrl, repositoryId)
        .then((entries) => {
          setFiles(entries);
          setExpandedDirs(new Set(collectDirectoryPaths(buildFileTree(entries))));
        })
        .catch((requestError) => {
          setError(requestError instanceof Error ? requestError.message : "Could not load files");
        }),
      listSymbols(apiBaseUrl, repositoryId)
        .then(setSymbols)
        .catch((requestError) => {
          setError(requestError instanceof Error ? requestError.message : "Could not load symbols");
        }),
      listDependencies(apiBaseUrl, repositoryId)
        .then(setDependencies)
        .catch((requestError) => {
          setError(requestError instanceof Error ? requestError.message : "Could not load dependencies");
        }),
      getRepositoryStats(apiBaseUrl, repositoryId)
        .then(setStats)
        .catch((requestError) => {
          setError(requestError instanceof Error ? requestError.message : "Could not load repository stats");
        }),
      getJobHistory(apiBaseUrl, repositoryId)
        .then(setJobHistory)
        .catch((requestError) => {
          setError(requestError instanceof Error ? requestError.message : "Could not load indexing history");
        }),
    ];
    void Promise.allSettled(requests).then(() => {
      if (active) setIsLoadingExplorer(false);
    });
    void loadGraph(undefined, 1, new Set(GRAPH_ENTITY_KINDS));
    return () => {
      active = false;
    };
  }, [repositoryId, indexStatus]);

  async function openSourceAt(path: string, startLine: number, endLine: number) {
    setError(null);
    setPendingLargeFile(null);
    try {
      setSelectedFile(await readFile(apiBaseUrl, repositoryId, path));
      setHighlightedLines([startLine, endLine]);
      setExpandedDirs((current) => {
        const next = new Set(current);
        for (const ancestor of ancestorDirectoryPaths(path)) next.add(ancestor);
        return next;
      });
      document.querySelector(".source-viewer")?.scrollIntoView({ behavior: "smooth", block: "center" });
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not open source file");
    }
  }

  function openEvidence(item: Evidence) {
    return openSourceAt(item.path, item.start_line, item.end_line);
  }

  function openCitation(citation: Citation) {
    return openSourceAt(citation.path, citation.start_line, citation.end_line);
  }

  async function submitChat(event: FormEvent) {
    event.preventDefault();
    const message = chatInput.trim();
    if (!message || !repositoryId.trim()) return;
    setError(null);
    const history: ChatTurn[] = chatMessages.map((entry) => ({
      role: entry.role,
      content: entry.text,
    }));
    setChatMessages((current) => [...current, { role: "user", text: message }]);
    setChatInput("");
    setIsAsking(true);
    try {
      const response = await askRepository(apiBaseUrl, repositoryId.trim(), message, history);
      setChatMessages((current) => [
        ...current,
        { role: "assistant", text: response.answer, citations: response.citations },
      ]);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not get an answer");
    } finally {
      setIsAsking(false);
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">AI SOFTWARE ENGINEER</p>
          <h1>Repository intelligence workspace</h1>
        </div>
        <span className={`status ${isOnline ? "" : "offline"}`}>
          <i /> {isOnline ? "Local API" : "Offline"}
        </span>
      </header>

      {!isOnline && (
        <div className="message offline">
          You're offline. Requests to the backend will fail until your connection comes back.
        </div>
      )}

      <section className="workspace">
        <aside className="sidebar">
          <p className="section-label">Repository workspace</p>
          <form className="register-form" onSubmit={registerRepository}>
            <label>
              Register repository
              <input
                value={repositoryName}
                onChange={(event) => setRepositoryName(event.target.value)}
                placeholder="Repository name"
                required
              />
            </label>
            <input
              value={sourceUrl}
              onChange={(event) => setSourceUrl(event.target.value)}
              placeholder="https://github.com/org/repo"
              type="url"
              required
            />
            <button type="submit" disabled={isRegistering}>
              {isRegistering ? "Registering..." : "Register"}
            </button>
          </form>
          <div className="repository-list">
            <p className="section-label">Repositories</p>
            {repositories.length === 0 && <p className="muted">No repositories registered.</p>}
            {repositories.map((repository) => (
              <div
                className={`repository-item ${repository.id === repositoryId ? "selected" : ""}`}
                key={repository.id}
              >
                <button
                  className="repository-select"
                  onClick={() => {
                    setRepositoryId(repository.id);
                    setIndexStatus(repository.status);
                    setChatMessages([]);
                  }}
                  type="button"
                >
                  <strong>{repository.name}</strong>
                  <span>{repository.status}</span>
                </button>
                <button
                  className="repository-remove"
                  onClick={() => void removeRepository(repository)}
                  type="button"
                  aria-label={`Remove ${repository.name}`}
                  title={`Remove ${repository.name}`}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
          <form className="index-form" onSubmit={queueIndexing}>
            <label>
              Index repository
              <input
                value={ref}
                onChange={(event) => setRef(event.target.value)}
                placeholder="Branch, tag, or default"
                required
              />
            </label>
            <button type="submit" disabled={isIndexing || !repositoryId.trim()}>
              {isIndexing ? "Queueing..." : "Queue indexing"}
            </button>
            {(indexStatus === "queued" || indexStatus === "indexing") && (
              <button type="button" className="cancel-indexing" disabled={isCancelling} onClick={() => void cancelIndexingJob()}>
                {isCancelling ? "Cancelling..." : "Cancel indexing"}
              </button>
            )}
            <span className="index-status">Status: {indexStatus}</span>
          </form>
          <label>
            Repository ID
            <input
              value={repositoryId}
              onChange={(event) => setRepositoryId(event.target.value)}
              placeholder="Paste a repository UUID"
              required
            />
          </label>
          <div className="architecture-note">
            <span>RETRIEVAL PIPELINE</span>
            <p>Semantic search + symbols + exact matches + dependency evidence</p>
          </div>
        </aside>

        <section className="content">
          <div className="intro">
            <p className="eyebrow">GROUNDED SEARCH</p>
            <h2>Ask your repository</h2>
            <p>Search indexed code and inspect the evidence used by the retrieval layer.</p>
          </div>

          <form className="query-form" onSubmit={submit}>
            <input
              className="query-input"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="e.g. Where is repository indexing implemented?"
              required
            />
            <button type="submit" disabled={isLoading || !repositoryId.trim()}>
              {isLoading ? "Searching..." : "Search"}
            </button>
          </form>

          {error && <div className="message error">{error}</div>}
          {!isLoading && !error && evidence.length === 0 && (
            <div className="empty-state">
              <span className="empty-icon">⌕</span>
              <h3>No evidence yet</h3>
              <p>Enter a repository ID and ask a question to inspect grounded results.</p>
            </div>
          )}
          {isLoading && <div className="message">Collecting repository evidence...</div>}

          <div className="results">
            {evidence.map((item) => (
              <article
                className="evidence-card evidence-selectable"
                key={`${item.path}:${item.start_line}:${item.symbol}`}
                onClick={() => void openEvidence(item)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") void openEvidence(item);
                }}
                role="button"
                tabIndex={0}
              >
                <div className="card-header">
                  <div>
                    <strong>{item.path}</strong>
                    {item.symbol && <span className="symbol">::{item.symbol}</span>}
                  </div>
                  <span className="score">{Math.round(Math.min(item.score, 1) * 100)}% match</span>
                </div>
                <div className="metadata">
                  <span>{item.language ?? "text"}</span>
                  <span>Lines {item.start_line}-{item.end_line}</span>
                  <button
                    type="button"
                    className="view-in-graph"
                    onClick={(event) => {
                      event.stopPropagation();
                      viewEvidenceInGraph(item);
                    }}
                  >
                    View in graph →
                  </button>
                  {item.sources.map((source) => (
                    <span key={source} title={`${source} signal score: ${(item.component_scores[source] ?? 0).toFixed(2)}`}>
                      {source} {(item.component_scores[source] ?? 0).toFixed(2)}
                    </span>
                  ))}
                </div>
                <pre><code>{item.content}</code></pre>
              </article>
            ))}
          </div>

          {indexStatus === "ready" && stats && (
            <section className="stats-panel">
              <div className="intro">
                <p className="eyebrow">REPOSITORY OVERVIEW</p>
                <h2>Indexing summary</h2>
              </div>
              <div className="stats-grid">
                <div className="stat-tile">
                  <span className="stat-value">{stats.file_count}</span>
                  <span className="stat-label">Files</span>
                </div>
                <div className="stat-tile">
                  <span className="stat-value">{stats.symbol_count}</span>
                  <span className="stat-label">Symbols</span>
                </div>
                <div className="stat-tile">
                  <span className="stat-value">{stats.dependency_count}</span>
                  <span className="stat-label">Dependencies</span>
                </div>
                <div className="stat-tile">
                  <span className="stat-value">{stats.parse_failures.length}</span>
                  <span className="stat-label">Parse failures</span>
                </div>
              </div>
              <div className="language-badges">
                {Object.entries(stats.languages)
                  .sort((a, b) => b[1] - a[1])
                  .map(([language, count]) => (
                    <span className="language-badge" key={language}>
                      {language} · {count}
                    </span>
                  ))}
              </div>
              {stats.parse_failures.length > 0 && (
                <div className="parse-failures">
                  <p className="section-label">Parse failures</p>
                  {stats.parse_failures.map((failure) => (
                    <div className="parse-failure" key={failure.path}>
                      <strong>{failure.path}</strong>
                      <span>{failure.reason}</span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {jobHistory.length > 0 && (
            <section className="job-history-panel">
              <div className="intro">
                <p className="eyebrow">INDEXING HISTORY</p>
                <h2>Past indexing jobs</h2>
              </div>
              <table className="job-history-table">
                <thead>
                  <tr>
                    <th>Ref</th>
                    <th>Status</th>
                    <th>Started</th>
                    <th>Duration</th>
                    <th>Error</th>
                  </tr>
                </thead>
                <tbody>
                  {jobHistory.map((job) => (
                    <tr key={job.job_id} className={`job-row job-${job.status}`}>
                      <td>{job.ref}</td>
                      <td>{job.status}</td>
                      <td>{new Date(job.started_at).toLocaleString()}</td>
                      <td>
                        {job.finished_at
                          ? `${(
                              (new Date(job.finished_at).getTime() - new Date(job.started_at).getTime()) /
                              1000
                            ).toFixed(1)}s`
                          : "—"}
                      </td>
                      <td>{job.error ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}

          {indexStatus === "ready" && (
            <section className="chat">
              <div className="intro">
                <p className="eyebrow">CONVERSATIONAL ANSWERS</p>
                <h2>Ask a question</h2>
                <p>Get a grounded answer from the configured LLM, with citations back into the source.</p>
              </div>
              <div className="chat-messages">
                {chatMessages.length === 0 && (
                  <p className="muted">No messages yet. Ask something about the indexed repository.</p>
                )}
                {chatMessages.map((message, index) => (
                  <div className={`chat-bubble ${message.role}`} key={index}>
                    <span className="chat-role">{message.role === "user" ? "You" : "Assistant"}</span>
                    <p>{message.text}</p>
                    {message.role === "assistant" && message.citations.length > 0 && (
                      <div className="chat-citations">
                        {message.citations.map((citation, citationIndex) => (
                          <button
                            type="button"
                            key={`${citation.path}:${citation.start_line}:${citationIndex}`}
                            onClick={() => void openCitation(citation)}
                          >
                            [{citationIndex + 1}] {citation.path}:{citation.start_line}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                {isAsking && <p className="muted">Thinking...</p>}
              </div>
              <form className="chat-form" onSubmit={submitChat}>
                <input
                  className="chat-input"
                  value={chatInput}
                  onChange={(event) => setChatInput(event.target.value)}
                  placeholder="e.g. How does repository indexing work?"
                  required
                />
                <button type="submit" disabled={isAsking || !chatInput.trim()}>
                  {isAsking ? "Thinking..." : "Ask"}
                </button>
              </form>
            </section>
          )}

          {indexStatus === "ready" && (
            <section className="explorer">
              <div className="explorer-header">
                <div>
                  <p className="section-label">Repository explorer</p>
                  <h3>{selectedFile?.path ?? "Select a file"}</h3>
                </div>
                <span className="muted">
                  {isLoadingExplorer ? "Loading…" : `${files.length} files · ${symbols.length} symbols`}
                </span>
              </div>
              {selectedFileDependencies.length > 0 && (
                <div className="dependency-row">
                  <span className="section-label">Depends on</span>
                  <div className="dependency-badges">
                    {selectedFileDependencies.map((dependency, index) =>
                      dependency.resolved_path ? (
                        <button
                          type="button"
                          className="dependency-badge resolved"
                          key={`${dependency.target}:${index}`}
                          title={dependency.target}
                          onClick={() => void openSourceAt(dependency.resolved_path as string, 1, 1)}
                        >
                          {dependency.resolved_path}
                        </button>
                      ) : (
                        <span className="dependency-badge" key={`${dependency.target}:${index}`} title={dependency.target}>
                          {dependency.target}
                        </span>
                      ),
                    )}
                  </div>
                </div>
              )}
              <div className="explorer-grid">
                <div className="file-list-panel">
                  <div className="explorer-tabs">
                    <button
                      type="button"
                      className={explorerView === "tree" ? "active" : ""}
                      onClick={() => setExplorerView("tree")}
                    >
                      Files
                    </button>
                    <button
                      type="button"
                      className={explorerView === "symbols" ? "active" : ""}
                      onClick={() => setExplorerView("symbols")}
                    >
                      Symbols
                    </button>
                  </div>
                  <input
                    className="file-search"
                    value={fileFilter}
                    onChange={(event) => setFileFilter(event.target.value)}
                    placeholder={explorerView === "tree" ? "Filter files..." : "Filter symbols..."}
                  />
                  <div className="file-list">
                    {explorerView === "tree" ? (
                      <>
                        <FileTree
                          nodes={visibleTree}
                          selectedPath={selectedFile?.path ?? null}
                          expandedDirs={visibleExpandedDirs}
                          onToggleDir={toggleDir}
                          onSelectFile={openFile}
                        />
                        {fileFilter.trim() && visibleTree.length === 0 && (
                          <p className="muted file-search-empty">No files match "{fileFilter.trim()}".</p>
                        )}
                      </>
                    ) : (
                      <>
                        {visibleSymbols.map((symbol) => (
                          <div
                            className="tree-row tree-file symbol-row"
                            key={`${symbol.path}:${symbol.qualified_name}:${symbol.line}`}
                          >
                            <button
                              type="button"
                              className="symbol-open"
                              title={symbol.path}
                              onClick={() => void openSourceAt(symbol.path, symbol.line, symbol.end_line)}
                            >
                              <span className="symbol-kind">{symbol.kind}</span>
                              {symbol.qualified_name}
                            </button>
                            <button
                              type="button"
                              className="symbol-refs"
                              title={`Find references to ${symbol.name}`}
                              onClick={() => findReferences(symbol.name)}
                            >
                              refs
                            </button>
                          </div>
                        ))}
                        {visibleSymbols.length === 0 && (
                          <p className="muted file-search-empty">No symbols match.</p>
                        )}
                      </>
                    )}
                  </div>
                </div>
                {pendingLargeFile ? (
                  <div className="large-file-notice">
                    <p>
                      <strong>{pendingLargeFile.path}</strong> is {formatBytes(pendingLargeFile.size)} and
                      is not previewed automatically.
                    </p>
                    <button type="button" onClick={loadPendingFileAnyway}>
                      Load anyway
                    </button>
                  </div>
                ) : (
                  <pre className="source-viewer">
                    {selectedFile ? highlightedLinesHtml.map((html, index) => {
                      const lineNumber = index + 1;
                      const highlighted = highlightedLines
                        ? lineNumber >= highlightedLines[0] && lineNumber <= highlightedLines[1]
                        : false;
                      return (
                        <span className={highlighted ? "source-line highlighted" : "source-line"} key={lineNumber}>
                          <span className="line-number">{lineNumber}</span>
                          <span dangerouslySetInnerHTML={{ __html: html }} />
                          {"\n"}
                        </span>
                      );
                    }) : <code>Choose a file to inspect its source.</code>}
                  </pre>
                )}
              </div>
            </section>
          )}

          {indexStatus === "ready" && graphData && (
            <section className="graph-panel">
              <div className="intro">
                <p className="eyebrow">KNOWLEDGE GRAPH</p>
                <h2>Explore the structure</h2>
                <p>Click a node to open it in the explorer and re-center the graph on it.</p>
              </div>
              <div className="graph-controls">
                <div className="graph-kind-filters">
                  {GRAPH_ENTITY_KINDS.map((kind) => (
                    <label className="graph-kind-filter" key={kind}>
                      <input
                        type="checkbox"
                        checked={graphEntityKinds.has(kind)}
                        onChange={() => toggleGraphEntityKind(kind)}
                      />
                      <span style={{ color: KIND_COLORS[kind] }}>●</span> {kind}
                    </label>
                  ))}
                </div>
                <label className="graph-depth">
                  Depth
                  <select
                    value={graphDepth}
                    onChange={(event) => changeGraphDepth(Number(event.target.value))}
                  >
                    {[1, 2, 3, 4].map((depth) => (
                      <option value={depth} key={depth}>
                        {depth}
                      </option>
                    ))}
                  </select>
                </label>
                <input
                  className="graph-search"
                  value={graphFilter}
                  onChange={(event) => setGraphFilter(event.target.value)}
                  placeholder="Highlight nodes..."
                />
                <button type="button" onClick={() => void loadGraph(undefined, graphDepth, graphEntityKinds)}>
                  Reset to root
                </button>
              </div>
              <Graph
                nodes={graphData.nodes}
                edges={graphData.edges}
                focusId={graphData.focus}
                highlightQuery={graphFilter}
                onSelectNode={selectGraphNode}
              />
              <p className="muted">{graphData.nodes.length} nodes · {graphData.edges.length} edges shown</p>
              {graphData.truncated && (
                <p className="graph-truncated-notice">
                  This view was capped for responsiveness - click a node to re-center and explore further, or narrow by entity type above.
                </p>
              )}
            </section>
          )}
        </section>
      </section>
    </main>
  );
}
