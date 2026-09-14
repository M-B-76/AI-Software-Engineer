import { FormEvent, useState } from "react";

import { Evidence, queryRepository } from "./api";

const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export function App() {
  const [repositoryId, setRepositoryId] = useState("");
  const [query, setQuery] = useState("");
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setEvidence([]);
    setIsLoading(true);
    try {
      const result = await queryRepository(apiBaseUrl, repositoryId.trim(), query.trim());
      setEvidence(result.evidence);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Request failed");
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">AI SOFTWARE ENGINEER</p>
          <h1>Repository intelligence workspace</h1>
        </div>
        <span className="status"><i /> Local API</span>
      </header>

      <section className="workspace">
        <aside className="sidebar">
          <p className="section-label">Repository workspace</p>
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
              <article className="evidence-card" key={`${item.path}:${item.start_line}:${item.symbol}`}>
                <div className="card-header">
                  <div>
                    <strong>{item.path}</strong>
                    {item.symbol && <span className="symbol">::{item.symbol}</span>}
                  </div>
                  <span className="score">{Math.round(item.score * 100)}% match</span>
                </div>
                <div className="metadata">
                  <span>{item.language ?? "text"}</span>
                  <span>Lines {item.start_line}-{item.end_line}</span>
                  {item.sources.map((source) => <span key={source}>{source}</span>)}
                </div>
                <pre><code>{item.content}</code></pre>
              </article>
            ))}
          </div>
        </section>
      </section>
    </main>
  );
}
