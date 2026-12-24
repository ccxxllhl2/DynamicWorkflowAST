import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  approveWorkflow,
  createBuild,
  getBuild,
  getRun,
  getToken,
  getWorkflow,
  listWorkflows,
  login,
  logout,
  me,
  rebuildBlock,
  setToken,
  signalRun,
  startRun,
  updateBlock,
} from "./api/client";
import AdminPanel from "./components/AdminPanel";
import MarkdownView from "./components/MarkdownView";
import McpAppModal from "./components/McpAppModal";
import type { BuildRecord, IRNode, McpAppPayload, RunRecord, SessionUser, WorkflowListItem, WorkflowManifest } from "./types";
import { buildBlockView, findBlock } from "./utils/block-view";
import "./App.css";

const BUILDING = new Set(["planning", "building", "assembling"]);
const STEPS = ["planning", "building", "assembling", "pending_approval", "published"];
const STATUS_RANK: Record<string, number> = {
  planning: 1,
  building: 2,
  assembling: 3,
  needs_input: 3,
  failed: 3,
  pending_approval: 4,
  published: 5,
};

type FlowNodeId = "input" | "block" | "output";

function progressWidth(status: string): string {
  if (status === "published") return "100%";
  if (status === "pending_approval") return "90%";
  if (status === "assembling") return "78%";
  if (status === "building") return "52%";
  if (status === "planning") return "22%";
  if (status === "needs_input" || status === "failed") return "52%";
  return "8%";
}

function progressText(build: BuildRecord | null, manifest: WorkflowManifest | null): string {
  if (!build && manifest?.status === "published") return "This workflow is published and ready to execute.";
  if (!build && manifest?.status === "pending_approval") return "This workflow is waiting for sign-off before it can be published.";
  if (!build) return "Create a workflow to see planning, building, assembling, sign-off, and published.";
  if (build.status === "planning") return "Planning the framework: clauses, block slots, and control flow.";
  if (build.status === "building") {
    const total = build.framework?.slots?.length || build.blocks.length || 0;
    const done = build.blocks.filter((item) => item.status === "built").length;
    const building = (build.framework?.slots || [])
      .filter((slot) => {
        const current = build.blocks.find((item) => item.block_id === slot.block_id);
        return !current || current.status === "building";
      })
      .map((slot) => slot.block_id);
    return `Building blocks in parallel: ${done} of ${total || "?"} done${building.length ? `. Now building ${building.join(", ")}` : ""}.`;
  }
  if (build.status === "assembling") return "Assembling block versions and validating the workflow.";
  if (build.status === "pending_approval") return "Build assembled. Sign off to publish this workflow.";
  if (build.status === "published") return "Build published. The workflow is ready to execute.";
  if (build.status === "needs_input") return "A block needs clarification. Open that block and rebuild only that block.";
  if (build.status === "failed") return build.errors?.[0] || "Build failed.";
  return build.status;
}

function blockState(
  blockId: string,
  build: BuildRecord | null,
  run: RunRecord | null,
): string {
  if (run) {
    const blocks = run.result?.blocks || run.snapshot?.blocks || {};
    if (blocks[blockId]) return "Done";
    if (run.paused && run.paused_block === blockId) return "Paused";
    if (run.status === "running" && run.current_block === blockId) return "Running";
    if (run.status === "completed") return blocks[blockId] ? "Done" : "Pending";
    return "Pending";
  }
  const built = build?.blocks.find((item) => item.block_id === blockId);
  if (built?.status === "built") return "Pending";
  if (built?.status === "failed") return "Needs input";
  if (build && BUILDING.has(build.status)) return "Building";
  return "Pending";
}

function findMcpApp(run: RunRecord | null): McpAppPayload | null {
  const blocks = run?.result?.blocks || run?.snapshot?.blocks || {};
  for (const block of Object.values(blocks)) {
    const app = block?._mcp_app;
    if (app && typeof app === "object" && "html" in (app as Record<string, unknown>)) {
      return app as McpAppPayload;
    }
  }
  const outputApp = run?.result?.output?._mcp_app;
  if (outputApp && typeof outputApp === "object") return outputApp as McpAppPayload;
  return null;
}

function outputText(value: Record<string, unknown> | undefined): string {
  if (!value) return "";
  if (typeof value.text === "string") return value.text;
  if (typeof value.markdown === "string") return value.markdown;
  return "";
}

export default function App() {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [loginName, setLoginName] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [signingIn, setSigningIn] = useState(false);
  const [tab, setTab] = useState<"workspace" | "admin">("workspace");
  const [workflows, setWorkflows] = useState<WorkflowListItem[]>([]);
  const [selected, setSelected] = useState<WorkflowListItem | null>(null);
  const [manifest, setManifest] = useState<WorkflowManifest | null>(null);
  const [requirement, setRequirement] = useState("");
  const [fileText, setFileText] = useState("");
  const [fileName, setFileName] = useState("");
  const [build, setBuild] = useState<BuildRecord | null>(null);
  const [run, setRun] = useState<RunRecord | null>(null);
  const [openBlock, setOpenBlock] = useState<string | null>(null);
  const [openNode, setOpenNode] = useState<FlowNodeId | null>(null);
  const [rebuildNote, setRebuildNote] = useState("");
  const [noticeOpen, setNoticeOpen] = useState(true);
  const [error, setError] = useState("");
  const [mcpApp, setMcpApp] = useState<McpAppPayload | null>(null);
  const [mcpClosed, setMcpClosed] = useState("");
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({
    input: { x: 36, y: 110 },
    block: { x: 280, y: 110 },
    output: { x: 524, y: 110 },
  });
  const buildRef = useRef<BuildRecord | null>(null);
  buildRef.current = build;

  const refresh = useCallback(async () => {
    const data = await listWorkflows();
    setWorkflows(data.items);
  }, []);

  useEffect(() => {
    if (!getToken()) {
      setAuthReady(true);
      return;
    }
    me()
      .then((session) => setUser(session))
      .catch(() => {
        setToken("");
        setUser(null);
      })
      .finally(() => setAuthReady(true));
  }, []);

  useEffect(() => {
    if (!user) return;
    refresh().catch((err: Error) => setError(err.message));
  }, [refresh, user]);

  const loadBuiltWorkflow = useCallback(async (workflowId: string, version?: string) => {
    const manifestRecord = await getWorkflow(workflowId, version);
    setManifest(manifestRecord);
    setSelected({
      workflow_id: manifestRecord.workflow_id,
      workflow_version: manifestRecord.workflow_version,
      name: manifestRecord.name,
      status: manifestRecord.status,
      created_at: "",
    });
    await refresh();
  }, [refresh]);

  useEffect(() => {
    if (!build || !BUILDING.has(build.status)) return;
    let cancelled = false;
    let inFlight = false;
    const timer = window.setInterval(() => {
      if (inFlight) return;
      inFlight = true;
      getBuild(build.build_id)
        .then(async (record) => {
          if (cancelled) return;
          const current = buildRef.current;
          if (current && current.build_id === record.build_id) {
            const previous = STATUS_RANK[current.status] || 0;
            const next = STATUS_RANK[record.status] || 0;
            if (next < previous) return;
          }
          setBuild(record);
          if (record.workflow_id && (record.status === "pending_approval" || record.status === "published")) {
            await loadBuiltWorkflow(record.workflow_id, record.workflow_version);
          }
        })
        .catch((err: Error) => {
          if (!cancelled) setError(err.message);
        })
        .finally(() => {
          inFlight = false;
        });
    }, 700);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [build, loadBuiltWorkflow]);

  useEffect(() => {
    if (!build?.workflow_id) return;
    if (build.status !== "pending_approval" && build.status !== "published") return;
    if (manifest?.workflow_id === build.workflow_id && manifest.status === build.status) return;
    loadBuiltWorkflow(build.workflow_id, build.workflow_version).catch((err: Error) => setError(err.message));
  }, [build, manifest, loadBuiltWorkflow]);

  useEffect(() => {
    const app = findMcpApp(run);
    if (!app) return;
    const key = `${run?.run_id || ""}:${app.resource_uri}`;
    if (mcpClosed === key) return;
    setMcpApp(app);
  }, [run, mcpClosed]);

  useEffect(() => {
    if (!run || run.status !== "running") return;
    const timer = window.setInterval(() => {
      getRun(run.run_id)
        .then((record) => {
          setRun(record);
          if (record.paused) setNoticeOpen(true);
        })
        .catch((err: Error) => setError(err.message));
    }, 800);
    return () => window.clearInterval(timer);
  }, [run]);

  const view = useMemo(() => {
    if (manifest) return buildBlockView(manifest.root);
    const slots = build?.framework?.slots || [];
    if (!slots.length) return null;
    return {
      cells: slots.map((slot) => ({
        blockId: slot.block_id,
        title: slot.block_id.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase()),
        kind: slot.kind,
        node: { type: slot.kind, block_id: slot.block_id },
      })),
      links: [],
    };
  }, [manifest, build]);

  async function openWorkflow(item: WorkflowListItem) {
    setSelected(item);
    setManifest(await getWorkflow(item.workflow_id, item.workflow_version));
    setRun(null);
    setOpenBlock(null);
    setOpenNode(null);
  }

  async function onBuild() {
    setError("");
    if (!requirement.trim()) {
      setError("Enter a requirement first.");
      return;
    }
    try {
      const record = await createBuild(requirement, fileText);
      setBuild(record);
      setManifest(null);
      setRun(null);
      setOpenBlock(null);
      setOpenNode(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onFile(file: File | undefined) {
    if (!file) return;
    const text = await file.text();
    setFileText(text);
    setFileName(file.name);
  }

  async function onExecute() {
    if (!manifest) return;
    setError("");
    const text = requirement.trim();
    if (!text) {
      setError("Enter the requirement to execute.");
      return;
    }
    try {
      const started = await startRun(manifest.workflow_id, { text, requirement: text });
      setRun(await getRun(started.run_id));
      setNoticeOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onRebuild() {
    if (!openBlock || !rebuildNote.trim()) return;
    setError("");
    try {
      if (build && (build.status === "needs_input" || build.status === "failed")) {
        const record = await rebuildBlock(build.build_id, openBlock, rebuildNote.trim());
        setBuild(record);
        if (record.workflow_id && (record.status === "pending_approval" || record.status === "published")) {
          await loadBuiltWorkflow(record.workflow_id, record.workflow_version);
        }
      } else if (manifest) {
        const next = await updateBlock(manifest.workflow_id, openBlock, rebuildNote.trim());
        setManifest(next);
        await refresh();
      }
      setRebuildNote("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onApprove() {
    const workflowId = manifest?.workflow_id || build?.workflow_id;
    const pending = manifest?.status === "pending_approval" || build?.status === "pending_approval";
    if (!workflowId || !pending || !user) return;
    setError("");
    try {
      const next = await approveWorkflow(workflowId, user.username, user.username);
      setManifest(next);
      if (build) setBuild({ ...build, status: "published" });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function onHitl(approved: boolean) {
    if (!run?.paused_block) return;
    await signalRun(run.run_id, run.paused_block, approved, approved ? "yes" : "no");
    setRun(await getRun(run.run_id));
  }

  function openPaused() {
    if (!run?.paused_block) return;
    setOpenBlock(run.paused_block);
    setOpenNode("block");
    setNoticeOpen(true);
  }

  const blockNode = openBlock && manifest ? findBlock(manifest.root, openBlock) : null;
  const blockResult = openBlock ? run?.result?.blocks?.[openBlock] || run?.snapshot?.blocks?.[openBlock] : undefined;
  const nodePhase = (() => {
    if (!run) return "before";
    if (openNode === "block" && run.status === "running" && run.current_block === openBlock && !blockResult) return "running";
    if (blockResult || run.status === "completed") return "after";
    if (run.status === "running") return "running";
    return "before";
  })();

  async function onLogin() {
    setError("");
    setSigningIn(true);
    try {
      const session = await login(loginName.trim(), loginPassword);
      setToken(session.token);
      setUser(session.user);
      setLoginPassword("");
      setTab("workspace");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSigningIn(false);
    }
  }

  async function onLogout() {
    try {
      await logout();
    } catch {
      /* session may already be gone */
    }
    setToken("");
    setUser(null);
    setTab("workspace");
    setWorkflows([]);
    setSelected(null);
    setManifest(null);
    setBuild(null);
    setRun(null);
  }

  if (!authReady) {
    return (
      <div className="app login-app">
        <p className="hint">Loading…</p>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="app login-app">
        <form
          className="login-card"
          onSubmit={(event) => {
            event.preventDefault();
            onLogin();
          }}
        >
          <h1>AgentIR</h1>
          <p className="hint">Sign in with an account created by an administrator.</p>
          {error && <p className="error">{error}</p>}
          <label>
            Username
            <input value={loginName} onChange={(event) => setLoginName(event.target.value)} autoComplete="username" />
          </label>
          <label>
            Password
            <input
              type="password"
              value={loginPassword}
              onChange={(event) => setLoginPassword(event.target.value)}
              autoComplete="current-password"
            />
          </label>
          <button className="primary" type="submit" disabled={signingIn || !loginName.trim() || !loginPassword}>
            {signingIn ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="app">
      <header className="header">
        <h1>AgentIR</h1>
        <div className="header-actions">
          <button className={tab === "workspace" ? "tab active" : "tab"} onClick={() => setTab("workspace")}>
            Workspace
          </button>
          {user.user_group === "admin" && (
            <button className={tab === "admin" ? "tab active" : "tab"} onClick={() => setTab("admin")}>
              Management
            </button>
          )}
          <span>
            {user.username} · {user.user_group}
          </span>
          <button className="tab" onClick={() => onLogout()}>
            Sign out
          </button>
        </div>
      </header>
      {tab === "admin" && user.user_group === "admin" ? (
        <AdminPanel />
      ) : (
      <>
      <div className="main">
        <aside className="sidebar">
          <h2>Workflows</h2>
          <ul className="wf-list">
            {workflows.map((item) => (
              <li
                key={`${item.workflow_id}-${item.workflow_version}`}
                className={`wf-item ${selected?.workflow_id === item.workflow_id && selected.workflow_version === item.workflow_version ? "selected" : ""}`}
                onClick={() => openWorkflow(item).catch((err: Error) => setError(err.message))}
              >
                <div className="wf-name">{item.name}</div>
                <div className="wf-meta">
                  <span>{item.workflow_version}</span>
                  <span>{item.status}</span>
                </div>
              </li>
            ))}
          </ul>
        </aside>
        <section className="content">
          {run?.paused && noticeOpen && (
            <div className="notice">
              <div>
                <strong>Workflow paused</strong>
                <p>{run.paused_block} is waiting for a decision.</p>
              </div>
              <button onClick={openPaused}>See Detail</button>
            </div>
          )}
          <h2>Create Workflow</h2>
          <textarea value={requirement} onChange={(event) => setRequirement(event.target.value)} placeholder="Describe the requirement" />
          <div className="actions">
            <label className="upload">
              Upload text file
              <input
                type="file"
                accept=".txt,.md,text/plain,text/markdown"
                onChange={(event) => onFile(event.target.files?.[0]).catch((err: Error) => setError(err.message))}
              />
            </label>
            {fileName && <span className="file-name">{fileName}</span>}
            <button className="primary" onClick={onBuild} disabled={Boolean(build && BUILDING.has(build.status))}>
              Create
            </button>
          </div>
          <div className="progress">
            <div className="progress-title">Build progress{build ? ` · ${build.status}` : ""}</div>
            <div className="chips">
              {STEPS.map((step) => (
                <span key={step} className={`chip ${build?.status === step ? "active" : ""} ${build && STEPS.indexOf(build.status) > STEPS.indexOf(step) ? "done" : ""}`}>
                  {step}
                </span>
              ))}
              {build?.status === "needs_input" && <span className="chip warn">needs_input</span>}
              {build?.status === "failed" && <span className="chip bad">failed</span>}
            </div>
            <div className="track">
              <div className="fill" style={{ width: progressWidth(build?.status || "") }} />
            </div>
            <p>{progressText(build, manifest)}</p>
            {build?.questions?.map((item) => (
              <p key={item.block_id} className="warn-text">
                {item.block_id}: {item.question || item.error}
              </p>
            ))}
          </div>
          <h3>Blocks</h3>
          <div className="block-row">
            {(view?.cells || []).map((cell, index) => (
              <div className="block-wrap" key={cell.blockId}>
                {index > 0 && (
                  <div className="block-link">
                    <span>{view?.links.find((link) => link.to === cell.blockId && !link.loop)?.label || ""}</span>
                  </div>
                )}
                <button className={`block-cell ${run?.paused_block === cell.blockId ? "paused" : ""}`} onClick={() => { setOpenBlock(cell.blockId); setOpenNode(null); }}>
                  <strong>{cell.title}</strong>
                  <span>{cell.kind}</span>
                  <em>{blockState(cell.blockId, build, run)}</em>
                </button>
              </div>
            ))}
          </div>
          {view?.links.filter((link) => link.loop).map((link) => (
            <div className="loop-line" key={`${link.from}-${link.to}`}>
              {link.label}
            </div>
          ))}
          {(manifest?.status === "pending_approval" || build?.status === "pending_approval") && (
            <button className="primary" onClick={onApprove}>
              Approve and publish
            </button>
          )}
          <button className="primary" onClick={onExecute} disabled={!manifest || manifest.status !== "published" || run?.status === "running"}>
            Execute
          </button>
          {run?.status === "failed" && <p className="error">{String(run.result?.error || "Run failed.")}</p>}
          {error && <p className="error">{error}</p>}
        </section>
      </div>

      {openBlock && blockNode && (
        <div className="overlay">
          <div className="modal flow-modal">
            <button className="close" onClick={() => { setOpenBlock(null); setOpenNode(null); }}>×</button>
            <h3>{openBlock}</h3>
            <p className="hint">Click a node for its details. Drag a node to move it.</p>
            <div className="flow-canvas">
              <FlowCanvas
                positions={positions}
                blockLabel={openBlock}
                onMove={(id, point) => setPositions((current) => ({ ...current, [id]: point }))}
                onSelect={(id) => setOpenNode(id)}
              />
            </div>
            <label className="rebuild">
              Rebuild this block
              <input value={rebuildNote} onChange={(event) => setRebuildNote(event.target.value)} placeholder="What should change in this block" />
            </label>
            <button onClick={onRebuild} disabled={!rebuildNote.trim()}>Rebuild</button>
          </div>
        </div>
      )}

      {openBlock && openNode && blockNode && (
        <div className="overlay overlay-top">
          <div className="modal">
            <button className="close" onClick={() => setOpenNode(null)}>×</button>
            <NodeDetail
              nodeId={openNode}
              block={blockNode}
              phase={nodePhase}
              run={run}
              result={blockResult}
              reviewText={reviewStory(run)}
              onHitl={onHitl}
            />
          </div>
        </div>
      )}
      </>
      )}
      {mcpApp && (
        <McpAppModal
          app={mcpApp}
          onClose={() => {
            setMcpClosed(`${run?.run_id || ""}:${mcpApp.resource_uri}`);
            setMcpApp(null);
          }}
        />
      )}
    </div>
  );
}

function reviewStory(run: RunRecord | null): string {
  const blocks = run?.snapshot?.blocks || run?.result?.blocks || {};
  for (const value of Object.values(blocks)) {
    if (typeof value.user_story === "string") return value.user_story;
    if (typeof value.text === "string") return value.text;
  }
  return "";
}

function FlowCanvas({
  positions,
  blockLabel,
  onMove,
  onSelect,
}: {
  positions: Record<string, { x: number; y: number }>;
  blockLabel: string;
  onMove: (id: FlowNodeId, point: { x: number; y: number }) => void;
  onSelect: (id: FlowNodeId) => void;
}) {
  const nodes: { id: FlowNodeId; label: string }[] = [
    { id: "input", label: "Input" },
    { id: "block", label: blockLabel },
    { id: "output", label: "Output" },
  ];
  return (
    <div className="flow-stage">
      <svg className="flow-lines">
        <line x1={(positions.input?.x || 0) + 120} y1={(positions.input?.y || 0) + 28} x2={positions.block?.x || 0} y2={(positions.block?.y || 0) + 28} />
        <line x1={(positions.block?.x || 0) + 140} y1={(positions.block?.y || 0) + 28} x2={positions.output?.x || 0} y2={(positions.output?.y || 0) + 28} />
      </svg>
      {nodes.map((node) => (
        <button
          key={node.id}
          className="flow-card"
          style={{ left: positions[node.id]?.x || 0, top: positions[node.id]?.y || 0 }}
          onClick={(event) => {
            if (event.currentTarget.dataset.dragged === "1") {
              event.currentTarget.dataset.dragged = "0";
              return;
            }
            onSelect(node.id);
          }}
          onPointerDown={(event) => {
            const target = event.currentTarget;
            const startX = event.clientX;
            const startY = event.clientY;
            const origin = positions[node.id] || { x: 0, y: 0 };
            target.dataset.dragged = "0";
            const move = (next: PointerEvent) => {
              if (Math.abs(next.clientX - startX) > 3 || Math.abs(next.clientY - startY) > 3) target.dataset.dragged = "1";
              onMove(node.id, { x: origin.x + next.clientX - startX, y: origin.y + next.clientY - startY });
            };
            const stop = () => {
              window.removeEventListener("pointermove", move);
              window.removeEventListener("pointerup", stop);
            };
            window.addEventListener("pointermove", move);
            window.addEventListener("pointerup", stop);
          }}
        >
          {node.label}
        </button>
      ))}
    </div>
  );
}

function NodeDetail({
  nodeId,
  block,
  phase,
  run,
  result,
  reviewText,
  onHitl,
}: {
  nodeId: FlowNodeId;
  block: IRNode;
  phase: string;
  run: RunRecord | null;
  result?: Record<string, unknown>;
  reviewText: string;
  onHitl: (approved: boolean) => void;
}) {
  if (block.type === "hitl" && run?.paused && run.paused_block === block.block_id && nodeId === "block") {
    return (
      <>
        <h3>{block.block_id}</h3>
        <p className="hint">Paused · waiting for review</p>
        <MarkdownView source={(block.prompt || "").replaceAll("{{user_story}}", reviewText || "{{user_story}}")} />
        {reviewText && <MarkdownView source={reviewText} />}
        <div className="hitl-actions">
          <button className="yes" onClick={() => onHitl(true)}>Yes</button>
          <button className="no" onClick={() => onHitl(false)}>No</button>
        </div>
      </>
    );
  }
  if (phase === "running" && nodeId !== "input") {
    return (
      <>
        <h3>{nodeId === "output" ? "Output" : block.block_id}</h3>
        <p className="running">Running</p>
      </>
    );
  }
  if (nodeId === "input") {
    const payload = run?.snapshot?.input || run?.input || run?.result?.input;
    return (
      <>
        <h3>Input</h3>
        <p className="hint">{payload ? "Run input" : "Pending"}</p>
        {payload && <pre>{JSON.stringify(payload, null, 2)}</pre>}
      </>
    );
  }
  if (nodeId === "output") {
    return (
      <>
        <h3>Output</h3>
        <p className="hint">{result ? "Block output" : "Pending"}</p>
        {result && <pre>{JSON.stringify(result, null, 2)}</pre>}
      </>
    );
  }
  if (phase === "before" || !result) {
    const source = block.type === "hitl" ? block.prompt || "" : block.instruction || block.tool || block.provider || "";
    return (
      <>
        <h3>{block.block_id}</h3>
        <p className="hint">Before run · {block.type === "hitl" ? "prompt" : "system prompt"}</p>
        <MarkdownView source={source || "No prompt yet."} />
        {block.type === "hitl" && run?.paused && (
          <div className="hitl-actions">
            <button className="yes" onClick={() => onHitl(true)}>Yes</button>
            <button className="no" onClick={() => onHitl(false)}>No, rewrite</button>
          </div>
        )}
      </>
    );
  }
  const markdown = outputText(result);
  return (
    <>
      <h3>{block.block_id}</h3>
      <p className="hint">After run · output</p>
      {markdown ? <MarkdownView source={markdown} /> : <pre>{JSON.stringify(result, null, 2)}</pre>}
    </>
  );
}
