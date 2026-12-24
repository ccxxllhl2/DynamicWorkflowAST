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
  result?: { input?: Record<string, unknown>; output?: Record<string, unknown>; blocks?: Record<string, Record<string, unknown>>; error?: string } | null;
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

export interface ApiEndpoint {
  endpoint_id: string;
  host_id: string;
  name: string;
  slug: string;
  method: string;
  path: string;
  headers: Record<string, string>;
  query: Record<string, string>;
  body_template: string;
  input_schema: Record<string, unknown>;
  description: string;
  enabled: boolean;
  tool_id: string;
  skill_path: string;
}

export interface ApiHost {
  host_id: string;
  name: string;
  slug: string;
  base_url: string;
  headers: Record<string, string>;
  auth_type: string;
  auth_header: string;
  auth_secret_set: boolean;
  timeout_seconds: number;
  description: string;
  allow_private: boolean;
  endpoints: ApiEndpoint[];
}

export interface McpTool {
  tool_row_id: string;
  server_id: string;
  tool_name: string;
  slug: string;
  description: string;
  input_schema: Record<string, unknown>;
  ui_resource_uri: string;
  enabled: boolean;
  tool_id: string;
  skill_path: string;
}

export interface McpServer {
  server_id: string;
  name: string;
  slug: string;
  transport: string;
  url: string;
  headers: Record<string, string>;
  auth_type: string;
  auth_header: string;
  auth_secret_set: boolean;
  description: string;
  allow_private: boolean;
  status: string;
  last_error: string;
  tools: McpTool[];
}

export interface ConnectorCatalog {
  hosts: ApiHost[];
  servers: McpServer[];
  catalog: string;
  skills: { tool_id: string; kind: string; display_name: string; skill_path: string }[];
}

export interface McpAppPayload {
  server_id: string;
  server_name: string;
  tool_name: string;
  resource_uri: string;
  html: string;
  csp?: Record<string, string[]>;
  prefers_border?: boolean;
}
