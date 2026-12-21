import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { NativeConnection, Worker } from "@temporalio/worker";
import * as activities from "./activities";

function loadEnv(): void {
  const envPath = fileURLToPath(new URL("../../../.env", import.meta.url));
  try {
    for (const line of readFileSync(envPath, "utf8").split(/\r?\n/)) {
      const stripped = line.trim();
      if (!stripped || stripped.startsWith("#") || !stripped.includes("=")) continue;
      const index = stripped.indexOf("=");
      const key = stripped.slice(0, index).trim();
      const value = stripped.slice(index + 1).trim();
      if (!(key in process.env)) process.env[key] = value;
    }
  } catch {
    // The process environment is enough when .env is absent.
  }
}

async function main(): Promise<void> {
  loadEnv();
  const address = process.env.TEMPORAL_ADDRESS || "localhost:7233";
  const taskQueue = process.env.AGENTIR_TEMPORAL_TASK_QUEUE || "agentir-runtime";
  const connection = await NativeConnection.connect({ address });
  const worker = await Worker.create({
    connection,
    namespace: process.env.TEMPORAL_NAMESPACE || "default",
    taskQueue,
    workflowsPath: fileURLToPath(new URL("./workflows.ts", import.meta.url)),
    activities,
  });
  console.log(`AgentIR Temporal worker listening on ${taskQueue} @ ${address}`);
  await worker.run();
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
