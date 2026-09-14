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

export async function queryRepository(
  apiBaseUrl: string,
  repositoryId: string,
  query: string,
  limit = 10,
): Promise<RetrievalResponse> {
  const response = await fetch(
    `${apiBaseUrl}/repositories/${repositoryId}/query`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, limit }),
    },
  );
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Request failed with status ${response.status}`);
  }
  return response.json() as Promise<RetrievalResponse>;
}
