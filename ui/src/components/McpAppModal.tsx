import { useEffect, useRef, useState } from "react";
import { callMcpTool } from "../api/client";
import type { McpAppPayload } from "../types";

function cspContent(csp: Record<string, string[]> | undefined): string {
  const connect = (csp?.connectDomains || []).join(" ");
  const resources = (csp?.resourceDomains || []).join(" ");
  const frames = (csp?.frameDomains || []).join(" ");
  return [
    "default-src 'none'",
    `script-src 'unsafe-inline' ${resources}`.trim(),
    `style-src 'unsafe-inline' ${resources}`.trim(),
    `img-src data: ${resources}`.trim(),
    `font-src data: ${resources}`.trim(),
    connect ? `connect-src ${connect}` : "connect-src 'none'",
    frames ? `frame-src ${frames}` : "frame-src 'none'",
  ].join("; ");
}

function withCsp(html: string, csp: Record<string, string[]> | undefined): string {
  const meta = `<meta http-equiv="Content-Security-Policy" content="${cspContent(csp)}" />`;
  if (html.includes("<head>")) return html.replace("<head>", `<head>${meta}`);
  return `<!doctype html><html><head>${meta}</head><body>${html}</body></html>`;
}

export default function McpAppModal({ app, onClose }: { app: McpAppPayload; onClose: () => void }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const node = frame.current;
    if (!node) return;
    const load = () => {
      node.contentWindow?.postMessage({ type: "agentir-load-app", html: withCsp(app.html, app.csp) }, "*");
    };
    node.addEventListener("load", load);
    if (node.contentDocument?.readyState === "complete") load();
    return () => node.removeEventListener("load", load);
  }, [app]);

  useEffect(() => {
    async function onMessage(event: MessageEvent) {
      const data = event.data;
      if (!data || data.jsonrpc !== "2.0") return;
      const source = frame.current?.contentWindow;
      if (!source) return;
      if (data.method === "ui/initialize") {
        source.postMessage(
          {
            jsonrpc: "2.0",
            id: data.id,
            result: {
              protocolVersion: "2026-01-26",
              hostInfo: { name: "AgentIR", version: "0.2.0" },
              hostCapabilities: { serverTools: {}, logging: {} },
              hostContext: {
                theme: "dark",
                displayMode: fullscreen ? "fullscreen" : "inline",
                availableDisplayModes: ["inline", "fullscreen"],
                platform: "web",
                toolInfo: { tool: { name: app.tool_name } },
              },
            },
          },
          "*",
        );
        setReady(true);
        return;
      }
      if (data.method === "ping") {
        source.postMessage({ jsonrpc: "2.0", id: data.id, result: {} }, "*");
        return;
      }
      if (data.method === "tools/call") {
        try {
          const result = await callMcpTool(app.server_id, String(data.params?.name || ""), data.params?.arguments || {});
          source.postMessage(
            {
              jsonrpc: "2.0",
              id: data.id,
              result: { content: result.content || [{ type: "text", text: String(result.text || "") }] },
            },
            "*",
          );
        } catch (err) {
          source.postMessage(
            { jsonrpc: "2.0", id: data.id, error: { code: -32000, message: err instanceof Error ? err.message : String(err) } },
            "*",
          );
        }
      }
    }
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [app, fullscreen]);

  return (
    <div className="mcp-overlay" onClick={onClose}>
      <div className={`mcp-stage ${fullscreen ? "full" : ""}`} onClick={(event) => event.stopPropagation()}>
        <header className="mcp-bar">
          <div>
            <p className="mcp-kicker">MCP App</p>
            <h3>{app.tool_name}</h3>
            <span>{app.server_name}</span>
          </div>
          <div className="mcp-actions">
            <em>{ready ? "Live" : "Starting"}</em>
            <button type="button" onClick={() => setFullscreen((value) => !value)}>
              {fullscreen ? "Inline" : "Fullscreen"}
            </button>
            <button type="button" className="mcp-close" onClick={onClose}>
              Close
            </button>
          </div>
        </header>
        <iframe
          ref={frame}
          className={app.prefers_border === false ? "mcp-frame bare" : "mcp-frame"}
          title={app.tool_name}
          src="/mcp-sandbox.html"
          sandbox="allow-scripts allow-forms allow-same-origin"
        />
      </div>
    </div>
  );
}
