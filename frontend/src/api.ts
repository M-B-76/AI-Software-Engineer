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
  status: "registered" | "queued";
  created_at: string;
};

async function requestJson<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Request failed with status ${response.status}`);
  }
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
