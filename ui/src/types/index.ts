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
  expression?: string;
  workflow?: string;
  max_iterations?: number;
  steps?: IRNode[];
  branches?: IRNode[];
  true_branch?: IRNode;
  false_branch?: IRNode;
  body?: IRNode;
  instruction?: string;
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
  questions: { block_id: string; question: string; error: string }[];
  blocks: { block_id: string; status: string; error: string; question: string }[];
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
