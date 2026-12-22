const BASE = "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    try {
      const body = JSON.parse(text) as { detail?: unknown };
      if (typeof body.detail === "string") throw new Error(body.detail);
      if (Array.isArray(body.detail)) {
        const first = body.detail[0] as { msg?: string } | undefined;
        throw new Error(first?.msg || text);
      }
    } catch (err) {
      if (err instanceof Error && err.message !== text) throw err;
    }
    throw new Error(text);
  }
  return res.json() as Promise<T>;
}

export const listWorkflows = () => request<{ items: import("../types").WorkflowListItem[] }>("/api/v1/workflows");
export const getWorkflow = (id: string, version?: string) =>
  request<import("../types").WorkflowManifest>(
    `/api/v1/workflows/${id}${version ? `?version=${encodeURIComponent(version)}` : ""}`,
  );
export const createBuild = (requirement: string, file_text: string) =>
  request<import("../types").BuildRecord>("/api/v1/builds", {
    method: "POST",
    body: JSON.stringify({ requirement, file_text }),
  });
export const getBuild = (buildId: string) => request<import("../types").BuildRecord>(`/api/v1/builds/${buildId}`);
export const rebuildBlock = (buildId: string, blockId: string, clarification: string) =>
  request<import("../types").BuildRecord>(`/api/v1/builds/${buildId}/blocks/${blockId}/rebuild`, {
    method: "POST",
    body: JSON.stringify({ clarification }),
  });
export const updateBlock = (id: string, blockId: string, instruction: string) =>
  request<import("../types").WorkflowManifest>(`/api/v1/workflows/${id}/blocks/${blockId}/update`, {
    method: "POST",
    body: JSON.stringify({ instruction, actor: "operator" }),
  });
export const startRun = (id: string, input: Record<string, unknown>) =>
  request<{ run_id: string; status: string }>(`/api/v1/workflows/${id}/runs`, {
    method: "POST",
    body: JSON.stringify({ input }),
  });
export const getRun = (runId: string) => request<import("../types").RunRecord>(`/api/v1/runs/${runId}`);
export const signalRun = (runId: string, blockId: string, approved: boolean, notes: string) =>
  request(`/api/v1/runs/${runId}/signals`, {
    method: "POST",
    body: JSON.stringify({ block_id: blockId, approved, notes }),
  });
