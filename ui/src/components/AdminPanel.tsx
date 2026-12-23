import { useEffect, useState } from "react";
import { createUser, getModels, listUsers, setModels } from "../api/client";
import type { AccountUser, McpAppPayload, ModelSettings } from "../types";
import ConnectorAdmin from "./ConnectorAdmin";
import McpAppModal from "./McpAppModal";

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

  async function refresh() {
    const [accountData, modelData] = await Promise.all([listUsers(), getModels()]);
    setUsers(accountData.items);
    setModelState(modelData);
    setProvider(modelData.current.provider);
    setPlanner(modelData.current.planner_model);
    setBuilder(modelData.current.builder_model);
  }

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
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

  return (
    <section className="content admin">
      <h2>Management</h2>
      {error && <p className="error">{error}</p>}
      {saved && <p className="hint">{saved}</p>}

      <div className="admin-card">
        <h3>Add account</h3>
        <p className="hint">There is no self-registration. Create the username and password here.</p>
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
          {busy ? "Working…" : "Add account"}
        </button>
      </div>

      <div className="admin-card">
        <h3>Accounts</h3>
        <ul className="account-list">
          {users.map((item) => (
            <li key={item.user_id}>
              <strong>{item.username}</strong>
              <span>{item.user_group}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="admin-card">
        <h3>System models</h3>
        <p className="hint">Choose the vendor and the planner and builder models. DeepSeek offers Pro and Flash.</p>
        <label>
          Provider
          <select value={provider} onChange={(event) => onProvider(event.target.value)}>
            {(models?.providers || []).map((item) => (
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
      </div>

      <ConnectorAdmin onApp={setApp} />
      {app && <McpAppModal app={app} onClose={() => setApp(null)} />}
    </section>
  );
}
