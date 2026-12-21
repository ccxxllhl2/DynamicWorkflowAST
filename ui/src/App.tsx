import { useCallback, useEffect, useState } from "react";
import {
  approveWorkflow,
  createBuild,
  getRun,
  getWorkflow,
  listWorkflows,
  rebuildBlock,
  signalRun,
  startRun,
  updateBlock,
} from "./api/client";
import WorkflowGraph from "./components/WorkflowGraph";
import type { BuildRecord, WorkflowListItem, WorkflowManifest } from "./types";
import "./App.css";

export default function App() {
  const [workflows, setWorkflows] = useState<WorkflowListItem[]>([]);
  const [selected, setSelected] = useState<WorkflowListItem | null>(null);
  const [manifest, setManifest] = useState<WorkflowManifest | null>(null);
  const [requirement, setRequirement] = useState("");
  const [fileText, setFileText] = useState("");
  const [build, setBuild] = useState<BuildRecord | null>(null);
  const [clarification, setClarification] = useState("");
  const [blockId, setBlockId] = useState("write");
  const [runText, setRunText] = useState("please review the contract");
  const [runInfo, setRunInfo] = useState("");
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    const data = await listWorkflows();
    setWorkflows(data.items);
  }, []);

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
  }, [refresh]);

  async function openWorkflow(item: WorkflowListItem) {
    setSelected(item);
    setManifest(await getWorkflow(item.workflow_id, item.workflow_version));
  }

  async function onBuild() {
    setError("");
    if (!requirement.trim()) {
      setError("请先填写需求");
      return;
    }
    try {
      const record = await createBuild(requirement, fileText);
      setBuild(record);
      await refresh();
      if (record.workflow_id) {
        const latest = (await listWorkflows()).items.find((item) => item.workflow_id === record.workflow_id);
        if (latest) await openWorkflow(latest);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onRebuild() {
    if (!build) return;
    setError("");
    try {
      const record = await rebuildBlock(build.build_id, blockId, clarification);
      setBuild(record);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onApprove() {
    if (!manifest) return;
    setManifest(await approveWorkflow(manifest.workflow_id));
    await refresh();
  }

  async function onUpdate() {
    if (!manifest) return;
    setError("");
    try {
      const next = await updateBlock(manifest.workflow_id, blockId, clarification);
      setManifest(next);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onRun() {
    if (!manifest) return;
    setError("");
    try {
      const started = await startRun(manifest.workflow_id, runText);
      setRunInfo(`run ${started.run_id} ${started.status}`);
      const current = await getRun(started.run_id);
      setRunInfo(JSON.stringify(current, null, 2));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onSignal() {
    const match = runInfo.match(/"run_id": "([^"]+)"/);
    if (!match) return;
    await signalRun(match[1], "approve");
    setRunInfo(JSON.stringify(await getRun(match[1]), null, 2));
  }

  return (
    <div className="app">
      <header className="header">
        <h1>AgentIR Control Plane</h1>
        <span>只读流程 · 对话更新 block · Temporal 执行</span>
      </header>
      <div className="main">
        <aside className="sidebar">
          <h2>工作流</h2>
          <ul className="wf-list">
            {workflows.map((item) => (
              <li
                key={`${item.workflow_id}-${item.workflow_version}`}
                className={`wf-item ${selected?.workflow_version === item.workflow_version && selected.workflow_id === item.workflow_id ? "selected" : ""}`}
                onClick={() => openWorkflow(item).catch((err: Error) => setError(err.message))}
              >
                <div className="wf-name">{item.name}</div>
                <div className="wf-meta">
                  <span>{item.workflow_version}</span>
                  <span className={`status-tag status-${item.status}`}>{item.status}</span>
                </div>
              </li>
            ))}
          </ul>
        </aside>
        <section className="content">
          <div className="panel">
            <h2>发起构建</h2>
            <textarea value={requirement} onChange={(e) => setRequirement(e.target.value)} placeholder="描述复杂需求" />
            <textarea value={fileText} onChange={(e) => setFileText(e.target.value)} placeholder="可选：粘贴文件内容" />
            <button onClick={onBuild}>构建工作流</button>
            {build && (
              <div>
                <p>构建状态：{build.status}</p>
                {build.questions?.map((item) => (
                  <p key={item.block_id}>
                    {item.block_id}: {item.question}
                  </p>
                ))}
                <input value={blockId} onChange={(e) => setBlockId(e.target.value)} placeholder="block_id" />
                <input value={clarification} onChange={(e) => setClarification(e.target.value)} placeholder="只补充这一块" />
                <button onClick={onRebuild}>重建该 block</button>
              </div>
            )}
          </div>
          {manifest && (
            <>
              <div className="graph-wrap">
                <WorkflowGraph ir={manifest.root} />
              </div>
              <div className="panel">
                <p>
                  {manifest.name} · {manifest.workflow_version} · {manifest.status}
                </p>
                <button onClick={onApprove} disabled={manifest.status === "published"}>
                  签核发布
                </button>
                <button onClick={onUpdate} disabled={manifest.status !== "published"}>
                  对话更新 block
                </button>
                <input value={runText} onChange={(e) => setRunText(e.target.value)} />
                <button onClick={onRun} disabled={manifest.status !== "published"}>
                  在 Temporal 上运行
                </button>
                <button onClick={onSignal}>提交 HITL 通过</button>
                <pre>{runInfo}</pre>
              </div>
            </>
          )}
          {error && <p className="wf-error">{error}</p>}
        </section>
      </div>
    </div>
  );
}
