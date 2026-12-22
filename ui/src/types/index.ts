export interface SessionUser {
  user_id: string;
  username: string;
  user_group: "admin" | "user" | string;
}

export interface AccountUser {
  user_id: string;
  username: string;
  user_group: string;
  created_at: string;
}

export interface ModelOption {
  id: string;
  label: string;
}

export interface ModelProvider {
  id: string;
  label: string;
  ready: boolean;
  models: ModelOption[];
}

export interface ModelSettings {
  current: {
    provider: string;
    planner_model: string;
    builder_model: string;
  };
  providers: ModelProvider[];
}

export interface WorkflowListItem {
  workflow_id: string;
  workflow_version: string;
  name: string;
  status: string;
  created_at: string;
}

export interface IRNode {
  type: string;
  block_id?: string;
  provider?: string;
  tool?: string;
  prompt?: string;
  instruction?: string;
  expression?: string;
  workflow?: string;
  max_iterations?: number;
  until?: string;
  steps?: IRNode[];
  branches?: IRNode[];
  true_branch?: IRNode;
  false_branch?: IRNode;
  body?: IRNode;
}

export interface WorkflowManifest {
  workflow_id: string;
  workflow_version: string;
  name: string;
  status: string;
  root: IRNode;
  blocks: { block_id: string; block_version: string; kind: string }[];
}

export interface BuildRecord {
  build_id: string;
  status: string;
  workflow_id?: string;
  workflow_version?: string;
  framework?: { slots?: { block_id: string; kind: string }[]; root?: IRNode } | null;
  errors?: string[];
  questions: { block_id: string; question: string; error: string }[];
  blocks: { block_id: string; status: string; error: string; question: string; definition?: IRNode | null }[];
}

export interface RunRecord {
  run_id: string;
  workflow_id: string;
  workflow_version: string;
  status: string;
  input?: Record<string, unknown>;
  result?: { input?: Record<string, unknown>; output?: Record<string, unknown>; blocks?: Record<string, Record<string, unknown>> } | null;
  current_block?: string;
  paused?: boolean;
  paused_block?: string;
  snapshot?: {
    current_block?: string;
    input?: Record<string, unknown>;
    output?: Record<string, unknown>;
    blocks?: Record<string, Record<string, unknown>>;
  } | null;
}

export interface FlowNode {
  id: string;
  type: string;
  position: { x: number; y: number };
  data: { label: string; kind: string; irPath?: (string | number)[]; irNode?: IRNode };
  width?: number;
  height?: number;
}

export interface FlowEdge {
  id: string;
  source: string;
  target: string;
  label?: string;
  animated?: boolean;
  style?: Record<string, string>;
}

export interface SelectedNode {
  nodeId: string;
  irPath?: (string | number)[];
  label: string;
  kind: string;
  irNode: IRNode;
}
