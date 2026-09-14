export type Evidence = {
  path: string;
  symbol: string | null;
  language: string | null;
  start_line: number;
  end_line: number;
  content: string;
  score: number;
  sources: string[];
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
