import { useEffect, useState, type ReactNode } from "react";
import { createUser, getModels, listUsers, setModels } from "../api/client";
import type { AccountUser, McpAppPayload, ModelSettings } from "../types";
import ConnectorAdmin from "./ConnectorAdmin";
import McpAppModal from "./McpAppModal";

type Section = "accounts" | "models" | "api" | "mcp";

function TileIcon({ children }: { children: ReactNode }) {
  return (
    <span className="manage-icon" aria-hidden="true">
      <svg viewBox="0 0 48 48" fill="none">
        {children}
      </svg>
    </span>
  );
}

const TILES: { id: Section; title: string; detail: string; icon: ReactNode }[] = [
  {
    id: "accounts",
    title: "Accounts",
    detail: "Create users and assign admin or user.",
    icon: (
      <TileIcon>
        <circle cx="18" cy="16" r="6" stroke="currentColor" strokeWidth="2.4" />
        <path d="M8 36c1.4-6 5-9 10-9s8.6 3 10 9" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        <circle cx="32" cy="18" r="4.5" stroke="currentColor" strokeWidth="2.4" />
        <path d="M29 36c.8-4 3.2-6.2 7-6.2 2.2 0 4 .8 5.4 2.4" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
      </TileIcon>
    ),
  },
  {
    id: "models",
    title: "Models",
    detail: "Choose planner and builder models.",
    icon: (
      <TileIcon>
        <rect x="8" y="10" width="32" height="22" rx="4" stroke="currentColor" strokeWidth="2.4" />
        <path d="M16 38h16M24 32v6" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M15 21h6M27 21h6M15 26h18" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
      </TileIcon>
    ),
  },
  {
    id: "api",
    title: "Manage API",
    detail: "Hosts and the endpoints under each host.",
    icon: (
      <TileIcon>
        <path d="M10 16h18M10 24h28M10 32h14" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
        <circle cx="34" cy="16" r="4" stroke="currentColor" strokeWidth="2.4" />
        <circle cx="30" cy="32" r="4" stroke="currentColor" strokeWidth="2.4" />
      </TileIcon>
    ),
  },
  {
    id: "mcp",
    title: "Manage MCP Server",
    detail: "Remote MCP servers and their tools.",
    icon: (
      <TileIcon>
        <rect x="9" y="12" width="14" height="14" rx="3" stroke="currentColor" strokeWidth="2.4" />
        <rect x="25" y="22" width="14" height="14" rx="3" stroke="currentColor" strokeWidth="2.4" />
        <path d="M23 19h6M19 26v6" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
      </TileIcon>
    ),
  },
];

export default function AdminPanel() {
  const [users, setUsers] = useState<AccountUser[]>([]);
  const [models, setModelState] = useState<ModelSettings | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [group, setGroup] = useState("user");
  const [provider, setProvider] = useState("");
  const [planner, setPlanner] = useState("");
  const [builder, setBuilder] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);
  const [app, setApp] = useState<McpAppPayload | null>(null);
  const [section, setSection] = useState<Section | null>(null);
  const [addingAccount, setAddingAccount] = useState(false);
  const [loading, setLoading] = useState(true);

  async function refresh() {
    const [accountData, modelData] = await Promise.all([listUsers(), getModels()]);
    setUsers(accountData.items);
    setModelState(modelData);
    setProvider(modelData.current.provider);
    setPlanner(modelData.current.planner_model);
    setBuilder(modelData.current.builder_model);
  }

  useEffect(() => {
    refresh()
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const selected = models?.providers.find((item) => item.id === provider);
  const modelOptions = selected?.models || [];

  async function onCreate() {
    setError("");
    setSaved("");
    setBusy(true);
    try {
      await createUser(username.trim(), password, group);
      setUsername("");
      setPassword("");
      setGroup("user");
      setAddingAccount(false);
      await refresh();
      setSaved("Account created.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function onSaveModels() {
    setError("");
    setSaved("");
    setBusy(true);
    try {
      const next = await setModels(provider, planner, builder);
      setModelState(next);
      setSaved("Models updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  function onProvider(next: string) {
    setProvider(next);
    const options = models?.providers.find((item) => item.id === next)?.models || [];
    const first = options[0]?.id || "";
    setPlanner(first);
    setBuilder(first);
  }

  function closeManager() {
    setSection(null);
    setAddingAccount(false);
    setError("");
    setSaved("");
  }

  const title = TILES.find((item) => item.id === section)?.title || "Management";

  return (
    <section className="content admin">
      <h2>Management</h2>
      <p className="hint">Choose a management area. Each one opens its own resource panel.</p>

      <div className="manage-entries">
        {TILES.map((tile) => (
          <button key={tile.id} type="button" className="manage-entry" onClick={() => { setSection(tile.id); setError(""); setSaved(""); }}>
            {tile.icon}
            <strong>{tile.title}</strong>
            <span>{tile.detail}</span>
          </button>
        ))}
      </div>

      {section && (
        <div className="manager-overlay" onClick={closeManager}>
          <div className="manager-panel" onClick={(event) => event.stopPropagation()}>
            <header className="manager-head">
              <h2>{title}</h2>
              <button type="button" className="close" onClick={closeManager}>×</button>
            </header>
            {error && <p className="error">{error}</p>}
            {saved && <p className="hint">{saved}</p>}

            {section === "accounts" && (
              <div className="manager-body">
                <div className="connector-toolbar">
                  <p className="hint">There is no self-registration. Accounts are created here.</p>
                  <button className="primary" type="button" onClick={() => setAddingAccount(true)}>Add account</button>
                </div>
                {loading && <p className="hint">Loading accounts…</p>}
                <ul className="account-list">
                  {users.map((item) => (
                    <li key={item.user_id}>
                      <strong>{item.username}</strong>
                      <span>{item.user_group}</span>
                    </li>
                  ))}
                </ul>
                {addingAccount && (
                  <div className="overlay" onClick={() => setAddingAccount(false)}>
                    <div className="modal connector-modal" onClick={(event) => event.stopPropagation()}>
                      <button className="close" type="button" onClick={() => setAddingAccount(false)}>×</button>
                      <h3>Add account</h3>
                      <label>
                        Username
                        <input value={username} onChange={(event) => setUsername(event.target.value)} />
                      </label>
                      <label>
                        Password
                        <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} />
                      </label>
                      <label>
                        Group
                        <select value={group} onChange={(event) => setGroup(event.target.value)}>
                          <option value="user">user</option>
                          <option value="admin">admin</option>
                        </select>
                      </label>
                      <button className="primary" onClick={() => onCreate()} disabled={busy || !username.trim() || password.length < 6}>
                        {busy ? "Working…" : "Save account"}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            {section === "models" && (
              <div className="manager-body admin-card">
                <p className="hint">Choose the vendor and the planner and builder models. DeepSeek offers Pro and Flash.</p>
                {loading || !models ? (
                  <p className="hint">Loading models…</p>
                ) : (
                  <>
                    <label>
                      Provider
                      <select value={provider} onChange={(event) => onProvider(event.target.value)}>
                        {models.providers.map((item) => (
                          <option key={item.id} value={item.id} disabled={!item.ready}>
                            {item.label}
                            {item.ready ? "" : " (key missing)"}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Planner model
                      <select value={planner} onChange={(event) => setPlanner(event.target.value)}>
                        {modelOptions.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Builder model
                      <select value={builder} onChange={(event) => setBuilder(event.target.value)}>
                        {modelOptions.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <button className="primary" onClick={() => onSaveModels()} disabled={busy || !provider || !planner || !builder}>
                      {busy ? "Saving…" : "Save models"}
                    </button>
                  </>
                )}
              </div>
            )}

            {(section === "api" || section === "mcp") && <ConnectorAdmin section={section} onApp={setApp} />}
          </div>
        </div>
      )}

      {app && <McpAppModal app={app} onClose={() => setApp(null)} />}
    </section>
  );
}
