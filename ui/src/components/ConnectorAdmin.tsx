import { useEffect, useState, type ReactNode } from "react";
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
import type { ApiEndpoint, ApiHost, ConnectorCatalog, McpAppPayload, McpServer } from "../types";

function words(text: string): number {
  return (text.match(/[A-Za-z0-9_]+|[\u3400-\u9fff]/g) || []).length;
}

function FormModal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  return (
    <div className="overlay" onClick={onClose}>
      <div className="modal connector-modal" onClick={(event) => event.stopPropagation()}>
        <button className="close" type="button" onClick={onClose}>×</button>
        <h3>{title}</h3>
        {children}
      </div>
    </div>
  );
}

export default function ConnectorAdmin({
  section,
  onApp,
}: {
  section: "api" | "mcp";
  onApp: (app: McpAppPayload) => void;
}) {
  const [catalog, setCatalog] = useState<ConnectorCatalog | null>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [openHostId, setOpenHostId] = useState("");
  const [hostModal, setHostModal] = useState(false);
  const [endpointHost, setEndpointHost] = useState<ApiHost | null>(null);
  const [mcpModal, setMcpModal] = useState(false);
  const [openServerId, setOpenServerId] = useState("");

  const [hostName, setHostName] = useState("");
  const [baseUrl, setBaseUrl] = useState("https://");
  const [hostHeaders, setHostHeaders] = useState("{}");
  const [hostAuth, setHostAuth] = useState("none");
  const [hostSecret, setHostSecret] = useState("");
  const [hostDesc, setHostDesc] = useState("");

  const [epName, setEpName] = useState("");
  const [epMethod, setEpMethod] = useState("GET");
  const [epPath, setEpPath] = useState("/");
  const [epHeaders, setEpHeaders] = useState("{}");
  const [epQuery, setEpQuery] = useState("{}");
  const [epBody, setEpBody] = useState("");
  const [epDesc, setEpDesc] = useState("");

  const [mcpName, setMcpName] = useState("");
  const [mcpTransport, setMcpTransport] = useState("http");
  const [mcpUrl, setMcpUrl] = useState("https://");
  const [mcpHeaders, setMcpHeaders] = useState("{}");
  const [mcpDesc, setMcpDesc] = useState("");

  async function refresh() {
    const next = await listConnectors();
    setCatalog(next);
    if (!openHostId && next.hosts[0]) setOpenHostId(next.hosts[0].host_id);
    if (!openServerId && next.servers[0]) setOpenServerId(next.servers[0].server_id);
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
      throw err;
    }
  }

  function resetHostForm() {
    setHostName("");
    setBaseUrl("https://");
    setHostHeaders("{}");
    setHostAuth("none");
    setHostSecret("");
    setHostDesc("");
  }

  function resetEndpointForm() {
    setEpName("");
    setEpMethod("GET");
    setEpPath("/");
    setEpHeaders("{}");
    setEpQuery("{}");
    setEpBody("");
    setEpDesc("");
  }

  function resetMcpForm() {
    setMcpName("");
    setMcpTransport("http");
    setMcpUrl("https://");
    setMcpHeaders("{}");
    setMcpDesc("");
  }

  const hosts = catalog?.hosts || [];
  const servers = catalog?.servers || [];

  return (
    <div className="connector-page">
      {error && <p className="error">{error}</p>}
      {saved && <p className="hint">{saved}</p>}

      {section === "api" && (
        <>
          <div className="connector-toolbar">
            <div>
              <h3>API hosts</h3>
              <p className="hint">One host can hold many endpoints. Open a host to see its endpoint list.</p>
            </div>
            <button className="primary" type="button" onClick={() => { resetHostForm(); setHostModal(true); }}>
              Add host
            </button>
          </div>

          {!catalog && <p className="hint">Loading API hosts…</p>}
          {catalog && hosts.length === 0 && <p className="hint">No API hosts yet. Add a host, then add endpoints under it.</p>}

          <div className="resource-list">
            {hosts.map((host) => {
              const open = openHostId === host.host_id;
              return (
                <article key={host.host_id} className={`resource-card ${open ? "open" : ""}`}>
                  <button className="resource-summary" type="button" onClick={() => setOpenHostId(open ? "" : host.host_id)}>
                    <div>
                      <strong>{host.name}</strong>
                      <span>{host.base_url}</span>
                      <p>{host.description}</p>
                    </div>
                    <em>{host.endpoints.length} endpoints</em>
                  </button>
                  {open && (
                    <div className="endpoint-panel">
                      <div className="connector-toolbar compact">
                        <h4>Endpoints</h4>
                        <div className="toolbar-actions">
                          <button type="button" onClick={() => { resetEndpointForm(); setEndpointHost(host); }}>
                            Add endpoint
                          </button>
                          <button type="button" onClick={() => run(async () => { await deleteHost(host.host_id); }, "Host removed.").catch(() => undefined)}>
                            Delete host
                          </button>
                        </div>
                      </div>
                      {host.endpoints.length === 0 && <p className="hint">This host has no endpoints yet.</p>}
                      <ul className="endpoint-list">
                        {host.endpoints.map((endpoint: ApiEndpoint) => (
                          <li key={endpoint.endpoint_id}>
                            <div>
                              <strong>{endpoint.name}</strong>
                              <span className="method-pill">{endpoint.method}</span>
                              <code>{endpoint.path}</code>
                              <p>{endpoint.description}</p>
                              <code>{endpoint.skill_path}</code>
                            </div>
                            <div className="row-actions">
                              <button type="button" onClick={() => run(async () => { await testConnectorTool(endpoint.tool_id, {}); }, "Endpoint called.").catch(() => undefined)}>
                                Test
                              </button>
                              <button type="button" onClick={() => run(async () => { await deleteEndpoint(endpoint.endpoint_id); }, "Endpoint removed.").catch(() => undefined)}>
                                Delete
                              </button>
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        </>
      )}

      {section === "mcp" && (
        <>
          <div className="connector-toolbar">
            <div>
              <h3>MCP servers</h3>
              <p className="hint">Remote MCP over Streamable HTTP or SSE. Discover tools after a server is added.</p>
            </div>
            <button className="primary" type="button" onClick={() => { resetMcpForm(); setMcpModal(true); }}>
              Add server
            </button>
          </div>

          {!catalog && <p className="hint">Loading MCP servers…</p>}
          {catalog && servers.length === 0 && <p className="hint">No MCP servers yet.</p>}

          <div className="resource-list">
            {servers.map((server: McpServer) => {
              const open = openServerId === server.server_id;
              return (
                <article key={server.server_id} className={`resource-card ${open ? "open" : ""}`}>
                  <button className="resource-summary" type="button" onClick={() => setOpenServerId(open ? "" : server.server_id)}>
                    <div>
                      <strong>{server.name}</strong>
                      <span>{server.transport} · {server.status}</span>
                      <p>{server.description}</p>
                    </div>
                    <em>{server.tools.length} tools</em>
                  </button>
                  {open && (
                    <div className="endpoint-panel">
                      <div className="connector-toolbar compact">
                        <h4>Tools</h4>
                        <div className="toolbar-actions">
                          <button type="button" onClick={() => run(async () => { await discoverMcp(server.server_id); }, "Tools discovered.").catch(() => undefined)}>
                            Discover
                          </button>
                          <button type="button" onClick={() => run(async () => { await deleteMcpServer(server.server_id); }, "MCP server removed.").catch(() => undefined)}>
                            Delete server
                          </button>
                        </div>
                      </div>
                      {server.last_error && <p className="error">{server.last_error}</p>}
                      {server.tools.length === 0 && <p className="hint">No tools discovered yet.</p>}
                      <ul className="endpoint-list">
                        {server.tools.map((tool) => (
                          <li key={tool.tool_row_id}>
                            <div>
                              <strong>{tool.tool_name}</strong>
                              <span className="method-pill">{tool.enabled ? "enabled" : "disabled"}</span>
                              <p>{tool.description}</p>
                              <code>{tool.skill_path}</code>
                              {tool.ui_resource_uri && <p className="hint">MCP App {tool.ui_resource_uri}</p>}
                            </div>
                            <div className="row-actions">
                              <button
                                type="button"
                                onClick={() =>
                                  run(async () => {
                                    await updateMcpTool(tool.tool_row_id, { enabled: !tool.enabled });
                                  }, tool.enabled ? "Tool disabled." : "Tool enabled.").catch(() => undefined)
                                }
                              >
                                {tool.enabled ? "Disable" : "Enable"}
                              </button>
                              <button
                                type="button"
                                onClick={() =>
                                  run(async () => {
                                    const result = await testConnectorTool(tool.tool_id, {});
                                    const app = result._mcp_app as McpAppPayload | undefined;
                                    if (app) onApp(app);
                                  }, "MCP tool called.").catch(() => undefined)
                                }
                              >
                                Test
                              </button>
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        </>
      )}

      {hostModal && (
        <FormModal title="Add API host" onClose={() => setHostModal(false)}>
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
            type="button"
            disabled={!hostName.trim() || !hostDesc.trim() || words(hostDesc) > 50}
            onClick={() =>
              run(async () => {
                const savedHost = await saveHost({
                  name: hostName,
                  base_url: baseUrl,
                  headers: JSON.parse(hostHeaders || "{}"),
                  auth_type: hostAuth,
                  auth_secret: hostSecret,
                  description: hostDesc,
                  allow_private: true,
                });
                setOpenHostId(savedHost.host_id);
                setHostModal(false);
              }, "Host saved.").catch(() => undefined)
            }
          >
            Save host
          </button>
        </FormModal>
      )}

      {endpointHost && (
        <FormModal title={`Add endpoint to ${endpointHost.name}`} onClose={() => setEndpointHost(null)}>
          <label>Name<input value={epName} onChange={(event) => setEpName(event.target.value)} /></label>
          <label>
            Method
            <select value={epMethod} onChange={(event) => setEpMethod(event.target.value)}>
              {["GET", "POST", "PUT", "PATCH", "DELETE"].map((method) => <option key={method}>{method}</option>)}
            </select>
          </label>
          <label>Path<input value={epPath} onChange={(event) => setEpPath(event.target.value)} /></label>
          <label>Headers JSON<textarea value={epHeaders} onChange={(event) => setEpHeaders(event.target.value)} /></label>
          <label>Query JSON<textarea value={epQuery} onChange={(event) => setEpQuery(event.target.value)} /></label>
          <label>Body template<textarea value={epBody} onChange={(event) => setEpBody(event.target.value)} /></label>
          <label>Endpoint description<textarea value={epDesc} onChange={(event) => setEpDesc(event.target.value)} /></label>
          <p className="hint">{words(epDesc)} / 50 words</p>
          <button
            className="primary"
            type="button"
            disabled={!epName.trim() || !epDesc.trim() || words(epDesc) > 50}
            onClick={() =>
              run(async () => {
                await saveEndpoint(endpointHost.host_id, {
                  name: epName,
                  method: epMethod,
                  path: epPath,
                  headers: JSON.parse(epHeaders || "{}"),
                  query: JSON.parse(epQuery || "{}"),
                  body_template: epBody,
                  description: epDesc,
                });
                setOpenHostId(endpointHost.host_id);
                setEndpointHost(null);
              }, "Endpoint saved.").catch(() => undefined)
            }
          >
            Save endpoint
          </button>
        </FormModal>
      )}

      {mcpModal && (
        <FormModal title="Add MCP server" onClose={() => setMcpModal(false)}>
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
            type="button"
            disabled={!mcpName.trim() || !mcpDesc.trim() || words(mcpDesc) > 50}
            onClick={() =>
              run(async () => {
                const savedServer = await saveMcpServer({
                  name: mcpName,
                  transport: mcpTransport,
                  url: mcpUrl,
                  headers: JSON.parse(mcpHeaders || "{}"),
                  description: mcpDesc,
                  allow_private: true,
                });
                setOpenServerId(savedServer.server_id);
                setMcpModal(false);
              }, "MCP server saved.").catch(() => undefined)
            }
          >
            Save server
          </button>
        </FormModal>
      )}
    </div>
  );
}
