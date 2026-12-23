import AjvImport from "ajv";

const Ajv = ((AjvImport as unknown as { default?: typeof AjvImport }).default ?? AjvImport) as typeof AjvImport;
const ajv = new Ajv({ allErrors: true, strict: false });
const seen = new Map<string, Record<string, unknown>>();

type Json = Record<string, unknown>;

function validate(schema: Json, payload: Json, label: string): void {
  const check = ajv.compile(schema && Object.keys(schema).length ? schema : { type: "object" });
  if (!check(payload)) {
    throw new Error(`${label} schema mismatch: ${ajv.errorsText(check.errors)}`);
  }
}

async function invokeRemoteTool(tool: string, payload: Json, args: Json): Promise<Json> {
  const base = process.env.AGENTIR_API_URL || "http://127.0.0.1:8000";
  const token = process.env.AGENTIR_WORKER_TOKEN || "";
  if (!token) throw new Error("AGENTIR_WORKER_TOKEN is not set");
  const response = await fetch(`${base}/api/v1/internal/tools/invoke`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-AgentIR-Worker": token,
    },
    body: JSON.stringify({ tool, payload, arguments: args }),
  });
  const body = (await response.json()) as { detail?: string } & Json;
  if (!response.ok) throw new Error(body.detail || `tool invoke failed: ${response.status}`);
  return body;
}

function remember(key: string, value: Json): Json {
  const existing = seen.get(key);
  if (existing) return existing;
  seen.set(key, value);
  return value;
}

function fitOutput(schema: Json, result: Json, payload: Json): Json {
  const required = Array.isArray(schema.required) ? (schema.required as string[]) : [];
  const text = String(result.user_story || result.document || result.text || payload.requirement || payload.text || "");
  const next = { ...result, text: result.text || text };
  for (const key of required) {
    if (next[key] === undefined) next[key] = text;
  }
  return next;
}

function invokeLocal(providerId: string, instruction: string, payload: Json): Json {
  const text = String(payload.requirement ?? payload.text ?? payload.input ?? "");
  if (providerId === "local.analyst") {
    const lowered = text.toLowerCase();
    const analysis = `analyzed:${text.slice(0, 200)}`;
    return {
      analysis,
      summary: analysis,
      needs_review: lowered.includes("review") || text.includes("审批") || text.includes("合规"),
      instruction,
    };
  }
  if (providerId === "local.writer") {
    const story = `As a user, I want ${text.slice(0, 160)}, so that the requirement is met.`;
    return { document: story, user_story: story, text: story, instruction };
  }
  if (providerId === "local.reviewer") {
    return { approved: true, notes: "local reviewer accepted the draft", instruction };
  }
  throw new Error(`unknown local provider: ${providerId}`);
}

function safeCalc(expression: string): number {
  const tokens = expression.match(/\d+(?:\.\d+)?|[()+\-*/]/g) ?? [];
  if (tokens.join("") !== expression.replace(/\s+/g, "")) {
    throw new Error("calculator only accepts arithmetic expressions");
  }
  let index = 0;
  const peek = () => tokens[index];
  const eat = () => tokens[index++];

  const parseExpr = (): number => {
    let value = parseTerm();
    while (peek() === "+" || peek() === "-") {
      const op = eat();
      const right = parseTerm();
      value = op === "+" ? value + right : value - right;
    }
    return value;
  };
  const parseTerm = (): number => {
    let value = parseFactor();
    while (peek() === "*" || peek() === "/") {
      const op = eat();
      const right = parseFactor();
      value = op === "*" ? value * right : value / right;
    }
    return value;
  };
  const parseFactor = (): number => {
    const token = eat();
    if (token === "(") {
      const value = parseExpr();
      if (eat() !== ")") throw new Error("calculator only accepts arithmetic expressions");
      return value;
    }
    if (token === "-") return -parseFactor();
    if (!token || Number.isNaN(Number(token))) throw new Error("calculator only accepts arithmetic expressions");
    return Number(token);
  };

  const result = parseExpr();
  if (index !== tokens.length) throw new Error("calculator only accepts arithmetic expressions");
  return result;
}

export async function run_agent_block(request: Json): Promise<Json> {
  const key = String(request.idempotency_key);
  if (seen.has(key)) return seen.get(key)!;
  const payload = { ...((request.payload as Json) || {}) };
  validate((request.input_schema as Json) || { type: "object" }, payload, "input");
  const result = fitOutput((request.output_schema as Json) || { type: "object" }, invokeLocal(String(request.provider), String(request.instruction || ""), payload), payload);
  validate((request.output_schema as Json) || { type: "object" }, result, "output");
  return remember(key, result);
}

export async function run_tool_block(request: Json): Promise<Json> {
  const key = String(request.idempotency_key);
  if (seen.has(key)) return seen.get(key)!;
  const payload = { ...((request.payload as Json) || {}) };
  validate((request.input_schema as Json) || { type: "object" }, payload, "input");
  let result: Json;
  if (request.tool === "calculator") {
    result = { result: safeCalc(String(payload.expression || "")) };
  } else {
    result = await invokeRemoteTool(String(request.tool), payload, (request.arguments as Json) || {});
  }
  validate((request.output_schema as Json) || { type: "object" }, result, "output");
  return remember(key, result);
}
