import {
  condition,
  defineQuery,
  defineSignal,
  executeChild,
  proxyActivities,
  setHandler,
  workflowInfo,
} from "@temporalio/workflow";
import { evaluate } from "./expressions";
import type * as activities from "./activities";

type Json = Record<string, unknown>;

export const submitHitl = defineSignal<[Json]>("submit_hitl");
export const currentBlockQuery = defineQuery<string>("current_block");
export const snapshotQuery = defineQuery<Json>("snapshot");

export async function AgentIRWorkflow(request: Json): Promise<Json> {
  const hitl: Record<string, Json> = {};
  let currentBlock = "";
  const manifest = request.manifest as Json;
  const context: Json = {
    input: (request.input as Json) || {},
    output: {},
    blocks: {},
  };
  setHandler(submitHitl, (payload) => {
    const blockId = String(payload.block_id || "");
    if (blockId) hitl[blockId] = payload;
  });
  setHandler(currentBlockQuery, () => currentBlock);
  setHandler(snapshotQuery, () => ({
    current_block: currentBlock,
    input: context.input || {},
    output: context.output || {},
    blocks: context.blocks || {},
  }));
  context.output = await executeNode(manifest.root as Json, context, String(request.run_id), hitl, (blockId) => {
    currentBlock = blockId;
  });
  return context;
}

async function executeNode(
  node: Json,
  context: Json,
  runId: string,
  hitl: Record<string, Json>,
  setCurrent: (blockId: string) => void,
): Promise<Json> {
  const kind = String(node.type);
  if (kind === "sequence") {
    let output: Json = {};
    for (const step of (node.steps as Json[]) || []) {
      output = await executeNode(step, context, runId, hitl, setCurrent);
      context.output = output;
    }
    return output;
  }
  if (kind === "parallel") {
    const branches = (node.branches as Json[]) || [];
    const results = await Promise.all(branches.map((branch) => executeNode(branch, context, runId, hitl, setCurrent)));
    return { branches: results };
  }
  if (kind === "condition") {
    const chosen = evaluate(String(node.expression), context) ? (node.true_branch as Json) : (node.false_branch as Json);
    return executeNode(chosen, context, runId, hitl, setCurrent);
  }
  if (kind === "loop") {
    let output: Json = {};
    const limit = Number(node.max_iterations || 0);
    const until = String(node.until || "");
    for (let i = 0; i < limit; i += 1) {
      output = await executeNode(node.body as Json, context, runId, hitl, setCurrent);
      context.output = output;
      if (until && evaluate(until, context)) break;
    }
    return output;
  }
  if (kind === "subworkflow") {
    const child = await executeChild(AgentIRWorkflow, {
      workflowId: `${runId}:${String(node.workflow)}:${workflowInfo().attempt}`,
      args: [
        {
          manifest: node.manifest,
          input: (context.output as Json) || (context.input as Json) || {},
          run_id: `${runId}:${String(node.workflow)}`,
        },
      ],
    });
    return ((child as Json).output as Json) || {};
  }
  if (kind === "agent" || kind === "tool") {
    return runLeaf(node, context, runId, setCurrent);
  }
  if (kind === "hitl") {
    return waitHitl(node, context, hitl, setCurrent);
  }
  throw new Error(`unsupported node type: ${kind}`);
}

async function runLeaf(node: Json, context: Json, runId: string, setCurrent: (blockId: string) => void): Promise<Json> {
  const blockId = String(node.block_id);
  setCurrent(blockId);
  const payload = {
    ...(((context.input as Json) || {}) as Json),
    ...(((context.output as Json) || {}) as Json),
  };
  if (payload.text === undefined) {
    payload.text = String(((context.input as Json) || {}).text || "");
  }
  if (payload.requirement === undefined && payload.text) {
    payload.requirement = payload.text;
  }
  const timeoutSeconds = Number(node.timeout_seconds || 60);
  const activitiesForNode = proxyActivities<typeof activities>({
    startToCloseTimeout: `${timeoutSeconds} seconds`,
    retry: { maximumAttempts: Number(node.max_attempts || 3) },
  });
  const request = {
    provider: node.provider,
    tool: node.tool,
    arguments: node.arguments || {},
    instruction: node.instruction || "",
    payload,
    input_schema: node.input_schema || { type: "object" },
    output_schema: node.output_schema || { type: "object" },
    idempotency_key: `${runId}:${blockId}:${String(node.block_version || "1.0.0")}`,
  };
  const result =
    node.type === "agent" ? await activitiesForNode.run_agent_block(request) : await activitiesForNode.run_tool_block(request);
  (context.blocks as Json)[blockId] = result;
  context.output = result;
  return result;
}

async function waitHitl(
  node: Json,
  context: Json,
  hitl: Record<string, Json>,
  setCurrent: (blockId: string) => void,
): Promise<Json> {
  const blockId = String(node.block_id);
  setCurrent(blockId);
  delete (context.blocks as Json)[blockId];
  const timeoutSeconds = Number(node.timeout_seconds || 86400);
  const ready = await condition(() => blockId in hitl, `${timeoutSeconds} seconds`);
  if (!ready) throw new Error(`HITL timed out: ${blockId}`);
  const result = { ...hitl[blockId] };
  delete hitl[blockId];
  delete result.block_id;
  if (result.review === undefined && typeof result.approved === "boolean") {
    result.review = result.approved ? "yes" : "no";
  }
  (context.blocks as Json)[blockId] = result;
  context.output = result;
  return result;
}
