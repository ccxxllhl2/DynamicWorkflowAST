import { useEffect, useState } from "react";
import {
  deleteEndpoint,
  deleteHost,
  deleteMcpServer,
  discoverMcp,
  listConnectors,
  saveEndpoint,
  saveHost,
  saveMcpServer,
  testConnectorTool,
  updateMcpTool,
} from "../api/client";
import type { ApiHost, ConnectorCatalog, McpAppPayload, McpServer } from "../types";

function words(text: string): number {
  return (text.match(/[A-Za-z0-9_]+|[\u3400-\u9fff]/g) || []).length;
}

export default function ConnectorAdmin({ onApp }: { onApp: (app: McpAppPayload) => void }) {
  const [catalog, setCatalog] = useState<ConnectorCatalog | null>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [hostName, setHostName] = useState("");
  const [baseUrl, setBaseUrl] = useState("https://");
  const [hostHeaders, setHostHeaders] = useState("{}");
  const [hostAuth, setHostAuth] = useState("none");
  const [hostSecret, setHostSecret] = useState("");
  const [hostDesc, setHostDesc] = useState("");
  const [endpointHost, setEndpointHost] = useState("");
  const [epName, setEpName] = useState("");
  const [epMethod, setEpMethod] = useState("GET");
  const [epPath, setEpPath] = useState("/");
  const [epHeaders, setEpHeaders] = useState("{}");
  const [epDesc, setEpDesc] = useState("");
  const [mcpName, setMcpName] = useState("");
  const [mcpTransport, setMcpTransport] = useState("http");
  const [mcpUrl, setMcpUrl] = useState("https://");
  const [mcpHeaders, setMcpHeaders] = useState("{}");
  const [mcpDesc, setMcpDesc] = useState("");

  async function refresh() {
    const next = await listConnectors();
    setCatalog(next);
    if (!endpointHost && next.hosts[0]) setEndpointHost(next.hosts[0].host_id);
  }

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
  }, []);

  async function run(action: () => Promise<void>, ok: string) {
    setError("");
    setSaved("");
    try {
      await action();
      await refresh();
      setSaved(ok);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <>
      {error && <p className="error">{error}</p>}
      {saved && <p className="hint">{saved}</p>}

      <div className="admin-card">
        <h3>REST host</h3>
        <p className="hint">One host can hold many endpoints. Descriptions are limited to 50 words.</p>
        <label>Name<input value={hostName} onChange={(event) => setHostName(event.target.value)} /></label>
        <label>Base URL<input value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} /></label>
        <label>Headers JSON<textarea value={hostHeaders} onChange={(event) => setHostHeaders(event.target.value)} /></label>
        <label>
          Auth
          <select value={hostAuth} onChange={(event) => setHostAuth(event.target.value)}>
            <option value="none">none</option>
            <option value="bearer">bearer</option>
            <option value="api_key">api_key</option>
            <option value="basic">basic</option>
          </select>
        </label>
        <label>Secret<input type="password" value={hostSecret} onChange={(event) => setHostSecret(event.target.value)} /></label>
        <label>Connector description<textarea value={hostDesc} onChange={(event) => setHostDesc(event.target.value)} /></label>
        <p className="hint">{words(hostDesc)} / 50 words</p>
        <button
          className="primary"
          disabled={!hostName.trim() || !hostDesc.trim() || words(hostDesc) > 50}
          onClick={() =>
            run(async () => {
              await saveHost({
                name: hostName,
                base_url: baseUrl,
                headers: JSON.parse(hostHeaders || "{}"),
                auth_type: hostAuth,
                auth_secret: hostSecret,
                description: hostDesc,
                allow_private: true,
              });
              setHostName("");
              setHostDesc("");
              setHostSecret("");
            }, "Host saved. Planner catalog updated.")
          }
        >
          Save host
        </button>
      </div>

      <div className="admin-card">
        <h3>REST endpoint</h3>
        <label>
          Host
          <select value={endpointHost} onChange={(event) => setEndpointHost(event.target.value)}>
            {(catalog?.hosts || []).map((host) => (
              <option key={host.host_id} value={host.host_id}>{host.name}</option>
            ))}
          </select>
        </label>
        <label>Name<input value={epName} onChange={(event) => setEpName(event.target.value)} /></label>
        <label>
          Method
          <select value={epMethod} onChange={(event) => setEpMethod(event.target.value)}>
            {["GET", "POST", "PUT", "PATCH", "DELETE"].map((method) => <option key={method}>{method}</option>)}
          </select>
        </label>
        <label>Path<input value={epPath} onChange={(event) => setEpPath(event.target.value)} /></label>
        <label>Headers JSON<textarea value={epHeaders} onChange={(event) => setEpHeaders(event.target.value)} /></label>
        <label>Endpoint description<textarea value={epDesc} onChange={(event) => setEpDesc(event.target.value)} /></label>
        <p className="hint">{words(epDesc)} / 50 words</p>
        <button
          className="primary"
          disabled={!endpointHost || !epName.trim() || !epDesc.trim() || words(epDesc) > 50}
          onClick={() =>
            run(async () => {
              await saveEndpoint(endpointHost, {
                name: epName,
                method: epMethod,
                path: epPath,
                headers: JSON.parse(epHeaders || "{}"),
                description: epDesc,
              });
              setEpName("");
              setEpDesc("");
            }, "Endpoint saved. Skill generated.")
          }
        >
          Save endpoint
        </button>
      </div>

      <div className="admin-card">
        <h3>Configured REST connectors</h3>
        {(catalog?.hosts || []).map((host: ApiHost) => (
          <div key={host.host_id} className="connector-block">
            <div className="connector-head">
              <strong>{host.name}</strong>
              <span>{host.base_url}</span>
              <button onClick={() => run(async () => { await deleteHost(host.host_id); }, "Host removed.")}>Delete</button>
            </div>
            <p className="hint">{host.description}</p>
            {host.endpoints.map((endpoint) => (
              <div key={endpoint.endpoint_id} className="connector-tool">
                <div>
                  <strong>{endpoint.method} {endpoint.path}</strong>
                  <p>{endpoint.description}</p>
                  <code>{endpoint.skill_path}</code>
                </div>
                <div className="connector-actions">
                  <button onClick={() => run(async () => { await testConnectorTool(endpoint.tool_id, {}); }, "Endpoint called.")}>Test</button>
                  <button onClick={() => run(async () => { await deleteEndpoint(endpoint.endpoint_id); }, "Endpoint removed.")}>Delete</button>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>

      <div className="admin-card">
        <h3>MCP server</h3>
        <p className="hint">Remote MCP over Streamable HTTP or SSE. Discover tools after saving.</p>
        <label>Name<input value={mcpName} onChange={(event) => setMcpName(event.target.value)} /></label>
        <label>
          Transport
          <select value={mcpTransport} onChange={(event) => setMcpTransport(event.target.value)}>
            <option value="http">http</option>
            <option value="sse">sse</option>
          </select>
        </label>
        <label>URL<input value={mcpUrl} onChange={(event) => setMcpUrl(event.target.value)} /></label>
        <label>Headers JSON<textarea value={mcpHeaders} onChange={(event) => setMcpHeaders(event.target.value)} /></label>
        <label>Server description<textarea value={mcpDesc} onChange={(event) => setMcpDesc(event.target.value)} /></label>
        <p className="hint">{words(mcpDesc)} / 50 words</p>
        <button
          className="primary"
          disabled={!mcpName.trim() || !mcpDesc.trim() || words(mcpDesc) > 50}
          onClick={() =>
            run(async () => {
              await saveMcpServer({
                name: mcpName,
                transport: mcpTransport,
                url: mcpUrl,
                headers: JSON.parse(mcpHeaders || "{}"),
                description: mcpDesc,
                allow_private: true,
              });
              setMcpName("");
              setMcpDesc("");
            }, "MCP server saved.")
          }
        >
          Save MCP server
        </button>
      </div>

      <div className="admin-card">
        <h3>MCP tools</h3>
        {(catalog?.servers || []).map((server: McpServer) => (
          <div key={server.server_id} className="connector-block">
            <div className="connector-head">
              <strong>{server.name}</strong>
              <span>{server.transport} · {server.status}</span>
              <button onClick={() => run(async () => { await discoverMcp(server.server_id); }, "Tools discovered.")}>Discover</button>
              <button onClick={() => run(async () => { await deleteMcpServer(server.server_id); }, "MCP server removed.")}>Delete</button>
            </div>
            <p className="hint">{server.description}</p>
            {server.last_error && <p className="error">{server.last_error}</p>}
            {server.tools.map((tool) => (
              <div key={tool.tool_row_id} className="connector-tool">
                <div>
                  <strong>{tool.tool_name}</strong>
                  <p>{tool.description}</p>
                  <code>{tool.skill_path}</code>
                  {tool.ui_resource_uri && <p className="hint">MCP App {tool.ui_resource_uri}</p>}
                </div>
                <div className="connector-actions">
                  <button
                    onClick={() =>
                      run(async () => {
                        await updateMcpTool(tool.tool_row_id, { enabled: !tool.enabled });
                      }, tool.enabled ? "Tool disabled." : "Tool enabled.")
                    }
                  >
                    {tool.enabled ? "Disable" : "Enable"}
                  </button>
                  <button
                    onClick={() =>
                      run(async () => {
                        const result = await testConnectorTool(tool.tool_id, {});
                        const app = result._mcp_app as McpAppPayload | undefined;
                        if (app) onApp(app);
                      }, "MCP tool called.")
                    }
                  >
                    Test
                  </button>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>

      <div className="admin-card">
        <h3>Planner tool catalog</h3>
        <pre>{catalog?.catalog || "No connectors yet."}</pre>
      </div>
    </>
  );
}
