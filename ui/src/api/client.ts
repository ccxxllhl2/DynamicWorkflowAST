const BASE = "";
const TOKEN_KEY = "agentir_token";

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setToken(token: string) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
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

export const login = (username: string, password: string) =>
  request<{ token: string; user: import("../types").SessionUser }>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
export const logout = () => request<{ ok: boolean }>("/api/v1/auth/logout", { method: "POST" });
export const me = () => request<import("../types").SessionUser>("/api/v1/auth/me");
export const listUsers = () => request<{ items: import("../types").AccountUser[] }>("/api/v1/admin/users");
export const createUser = (username: string, password: string, user_group: string) =>
  request<import("../types").AccountUser>("/api/v1/admin/users", {
    method: "POST",
    body: JSON.stringify({ username, password, user_group }),
  });
export const getModels = () => request<import("../types").ModelSettings>("/api/v1/admin/models");
export const setModels = (provider: string, planner_model: string, builder_model: string) =>
  request<import("../types").ModelSettings>("/api/v1/admin/models", {
    method: "PUT",
    body: JSON.stringify({ provider, planner_model, builder_model }),
  });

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
export const approveWorkflow = (id: string, actor: string, approver: string) =>
  request<import("../types").WorkflowManifest>(`/api/v1/workflows/${id}/approve`, {
    method: "POST",
    body: JSON.stringify({ actor, approver }),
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

export const listConnectors = () => request<import("../types").ConnectorCatalog>("/api/v1/admin/connectors");
export const saveHost = (body: Record<string, unknown>, hostId?: string) =>
  request<import("../types").ApiHost>(hostId ? `/api/v1/admin/connectors/hosts/${hostId}` : "/api/v1/admin/connectors/hosts", {
    method: hostId ? "PUT" : "POST",
    body: JSON.stringify(body),
  });
export const deleteHost = (hostId: string) =>
  request(`/api/v1/admin/connectors/hosts/${hostId}`, { method: "DELETE" });
export const saveEndpoint = (hostId: string, body: Record<string, unknown>, endpointId?: string) =>
  request<import("../types").ApiEndpoint>(
    endpointId
      ? `/api/v1/admin/connectors/hosts/${hostId}/endpoints/${endpointId}`
      : `/api/v1/admin/connectors/hosts/${hostId}/endpoints`,
    { method: endpointId ? "PUT" : "POST", body: JSON.stringify(body) },
  );
export const deleteEndpoint = (endpointId: string) =>
  request(`/api/v1/admin/connectors/endpoints/${endpointId}`, { method: "DELETE" });
export const saveMcpServer = (body: Record<string, unknown>, serverId?: string) =>
  request<import("../types").McpServer>(serverId ? `/api/v1/admin/connectors/mcp/${serverId}` : "/api/v1/admin/connectors/mcp", {
    method: serverId ? "PUT" : "POST",
    body: JSON.stringify(body),
  });
export const deleteMcpServer = (serverId: string) =>
  request(`/api/v1/admin/connectors/mcp/${serverId}`, { method: "DELETE" });
export const discoverMcp = (serverId: string) =>
  request<import("../types").McpServer>(`/api/v1/admin/connectors/mcp/${serverId}/discover`, { method: "POST" });
export const updateMcpTool = (toolRowId: string, body: Record<string, unknown>) =>
  request<import("../types").McpTool>(`/api/v1/admin/connectors/mcp/tools/${toolRowId}`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
export const testConnectorTool = (toolId: string, args: Record<string, unknown>) =>
  request<Record<string, unknown>>(`/api/v1/admin/connectors/tools/${encodeURIComponent(toolId)}/test`, {
    method: "POST",
    body: JSON.stringify({ arguments: args }),
  });
export const callMcpTool = (serverId: string, toolName: string, args: Record<string, unknown>) =>
  request<Record<string, unknown>>("/api/v1/mcp/tools/call", {
    method: "POST",
    body: JSON.stringify({ server_id: serverId, tool_name: toolName, arguments: args }),
  });
