export type Evidence = {
  path: string;
  symbol: string | null;
  language: string | null;
  start_line: number;
  end_line: number;
  content: string;
  score: number;
  sources: string[];
  component_scores: Record<string, number>;
};

export type RetrievalResponse = {
  repository_id: string;
  query: string;
  evidence: Evidence[];
};

export type Repository = {
  id: string;
  name: string;
  source_url: string;
  status: "registered" | "queued" | "indexing" | "ready" | "failed";
  created_at: string;
};

export type IndexStatus = {
  repository_id: string;
  status: "registered" | "queued" | "indexing" | "ready" | "failed";
  ref: string | null;
  error: string | null;
};

export type IndexJobRecord = {
  job_id: string;
  ref: string;
  status: "registered" | "queued" | "indexing" | "ready" | "failed";
  started_at: string;
  finished_at: string | null;
  error: string | null;
};

export type FileEntry = {
  path: string;
  kind: string;
  language: string | null;
  size: number;
};

export type FileContent = {
  path: string;
  content: string;
  language: string | null;
};

export type Citation = {
  path: string;
  symbol: string | null;
  start_line: number;
  end_line: number;
};

export type SymbolEntry = {
  path: string;
  name: string;
  qualified_name: string;
  kind: string;
  line: number;
  end_line: number;
};

export type DependencyEntry = {
  source: string;
  target: string;
  kind: string;
  line: number | null;
  resolved_path: string | null;
};

export type RepositoryStats = {
  file_count: number;
  symbol_count: number;
  dependency_count: number;
  languages: Record<string, number>;
  parse_failures: { path: string; reason: string }[];
};

export type ChatTurn = {
  role: "user" | "assistant";
  content: string;
};

export type ChatResponse = {
  repository_id: string;
  message: string;
  answer: string;
  citations: Citation[];
  citations_valid: boolean;
};

async function requestJson<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Request failed with status ${response.status}`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function listRepositories(apiBaseUrl: string): Promise<Repository[]> {
  return requestJson<Repository[]>(`${apiBaseUrl}/repositories`);
}

export function createRepository(
  apiBaseUrl: string,
  name: string,
  sourceUrl: string,
): Promise<Repository> {
  return requestJson<Repository>(`${apiBaseUrl}/repositories`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, source_url: sourceUrl }),
  });
}

export function deleteRepository(
  apiBaseUrl: string,
  repositoryId: string,
): Promise<void> {
  return requestJson<void>(
    `${apiBaseUrl}/repositories/${repositoryId}`,
    { method: "DELETE" },
  );
}

export function indexRepository(
  apiBaseUrl: string,
  repositoryId: string,
  ref: string,
): Promise<IndexStatus> {
  return requestJson<IndexStatus>(
    `${apiBaseUrl}/repositories/${repositoryId}/index`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ref }),
    },
  );
}

export function getIndexStatus(
  apiBaseUrl: string,
  repositoryId: string,
): Promise<IndexStatus> {
  return requestJson<IndexStatus>(
    `${apiBaseUrl}/repositories/${repositoryId}/index`,
  );
}

export function cancelIndexing(
  apiBaseUrl: string,
  repositoryId: string,
): Promise<IndexStatus> {
  return requestJson<IndexStatus>(
    `${apiBaseUrl}/repositories/${repositoryId}/index`,
    { method: "DELETE" },
  );
}

export function getJobHistory(
  apiBaseUrl: string,
  repositoryId: string,
): Promise<IndexJobRecord[]> {
  return requestJson<IndexJobRecord[]>(
    `${apiBaseUrl}/repositories/${repositoryId}/jobs`,
  );
}

export function listFiles(apiBaseUrl: string, repositoryId: string): Promise<FileEntry[]> {
  return requestJson<FileEntry[]>(`${apiBaseUrl}/repositories/${repositoryId}/files`);
}

export function readFile(
  apiBaseUrl: string,
  repositoryId: string,
  path: string,
): Promise<FileContent> {
  return requestJson<FileContent>(
    `${apiBaseUrl}/repositories/${repositoryId}/files/${path
      .split("/")
      .map(encodeURIComponent)
      .join("/")}`,
  );
}

export function listSymbols(apiBaseUrl: string, repositoryId: string): Promise<SymbolEntry[]> {
  return requestJson<SymbolEntry[]>(`${apiBaseUrl}/repositories/${repositoryId}/symbols`);
}

export function getRepositoryStats(
  apiBaseUrl: string,
  repositoryId: string,
): Promise<RepositoryStats> {
  return requestJson<RepositoryStats>(`${apiBaseUrl}/repositories/${repositoryId}/stats`);
}

export function listDependencies(
  apiBaseUrl: string,
  repositoryId: string,
): Promise<DependencyEntry[]> {
  return requestJson<DependencyEntry[]>(`${apiBaseUrl}/repositories/${repositoryId}/dependencies`);
}

export function askRepository(
  apiBaseUrl: string,
  repositoryId: string,
  message: string,
  history: ChatTurn[] = [],
): Promise<ChatResponse> {
  return requestJson<ChatResponse>(
    `${apiBaseUrl}/repositories/${repositoryId}/ask`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, history }),
    },
  );
}

export async function queryRepository(
  apiBaseUrl: string,
  repositoryId: string,
  query: string,
  limit = 10,
): Promise<RetrievalResponse> {
  return requestJson<RetrievalResponse>(
    `${apiBaseUrl}/repositories/${repositoryId}/query`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, limit }),
    },
  );
}

export type GraphNode = {
  id: string;
  kind: string;
  name: string;
};

export type GraphEdge = {
  source: string;
  kind: string;
  target: string;
};

export type GraphResponse = {
  focus: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
};

export function getGraph(
  apiBaseUrl: string,
  repositoryId: string,
  options: { focus?: string; depth?: number; entityKinds?: string[]; relationshipKinds?: string[] } = {},
): Promise<GraphResponse> {
  const params = new URLSearchParams();
  if (options.focus) params.set("focus", options.focus);
  if (options.depth) params.set("depth", String(options.depth));
  for (const kind of options.entityKinds ?? []) params.append("entity_kind", kind);
  for (const kind of options.relationshipKinds ?? []) params.append("relationship_kind", kind);
  const query = params.toString();
  return requestJson<GraphResponse>(
    `${apiBaseUrl}/repositories/${repositoryId}/graph${query ? `?${query}` : ""}`,
  );
}
