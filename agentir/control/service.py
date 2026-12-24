"""Control-plane use cases: build, rebuild, approve, update block, start runs."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from typing import Any, Callable

from agentir.builder.assemble import assemble_workflow
from agentir.builder.block_builder import BlockBuilder
from agentir.connectors.admin import load_skills_for_text, planner_catalog, rebuild_skills
from agentir.ir.schema import bump_patch, workflow_from_dict, workflow_to_dict
from agentir.ir.walk import iter_leaves, replace_leaf
from agentir.planner.framework import FrameworkPlanner
from agentir.providers.registry import TOOL_IDS, ProviderRegistry
from agentir.store.db import ControlStore, new_id
from agentir.validator import validate_workflow

LLMCall = Callable[[str], str]

_SKIP_INPUT_KEYS = {"approved", "review", "feedback", "notes", "user_story"}


def normalize_run_input(manifest: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    """Fill planner-chosen required string fields from the requirement text."""
    data = dict(payload or {})
    text = ""
    for key in ("requirement", "text", "product_requirement", "input"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            text = value.strip()
            break
    if not text:
        for value in data.values():
            if isinstance(value, str) and value.strip():
                text = value.strip()
                break
    if text:
        data.setdefault("text", text)
        data.setdefault("requirement", text)

    required: list[str] = []
    schemas = [manifest.get("input_schema") or {}]

    def collect(node: Any) -> None:
        if not isinstance(node, dict):
            return
        if node.get("type") in {"agent", "tool", "hitl"}:
            schemas.append(node.get("input_schema") or {})
            return
        for key in ("steps", "branches"):
            for child in node.get(key) or []:
                collect(child)
        for key in ("true_branch", "false_branch", "body"):
            if key in node:
                collect(node[key])

    collect(manifest.get("root"))
    for schema in schemas:
        for key in schema.get("required") or []:
            if key not in required:
                required.append(str(key))
        properties = schema.get("properties") or {}
        for key, spec in properties.items():
            if key in required:
                continue
            if isinstance(spec, dict) and spec.get("type") == "string" and key not in _SKIP_INPUT_KEYS:
                # Keep optional aliases available when the UI only sent requirement text.
                if key in {"requirement", "text", "product_requirement"}:
                    required.append(str(key))

    for key in required:
        if key in _SKIP_INPUT_KEYS:
            continue
        current = data.get(key)
        if current in (None, "") and text:
            data[key] = text
    return data


class ControlService:
    def __init__(
        self,
        store: ControlStore,
        planner_llm: LLMCall,
        builder_llm: LLMCall,
        providers: ProviderRegistry | None = None,
    ) -> None:
        self.store = store
        self.planner = FrameworkPlanner(planner_llm)
        self.builder = BlockBuilder(builder_llm)
        self.providers = providers or ProviderRegistry()

    def seed_catalog(self) -> None:
        for provider_id, name in {
            "local.analyst": "Local analyst",
            "local.writer": "Local writer",
            "local.reviewer": "Local reviewer",
        }.items():
            self.store.upsert_provider(provider_id, "local", name)
        for tool_id in TOOL_IDS:
            self.store.upsert_tool(tool_id, tool_id)
        rebuild_skills(self.store)

    def begin_build(self, requirement: str, file_text: str = "") -> dict[str, Any]:
        build_id = self.store.create_build(requirement, file_text)
        return self.store.get_build(build_id) or {}

    def start_build(self, requirement: str, file_text: str = "") -> dict[str, Any]:
        build_id = self.store.create_build(requirement, file_text)
        return self.run_build(build_id)

    def run_build(self, build_id: str) -> dict[str, Any]:
        build = self.store.get_build(build_id)
        if build is None:
            raise KeyError(build_id)
        requirement = str(build.get("requirement") or "")
        file_text = str(build.get("file_text") or "")
        planned = self.planner.plan(
            requirement,
            file_text,
            providers=sorted(self.store.provider_ids()),
            tools=sorted(self.store.tool_ids()),
            tool_catalog=planner_catalog(self.store),
        )
        if not planned.success or planned.framework is None:
            self.store.update_build(
                build_id,
                status="failed",
                framework_json=planned.framework,
                errors_json=planned.errors,
            )
            self.store.add_audit("build_failed", "Framework planning failed", "system")
            return self.store.get_build(build_id) or {}

        framework = planned.framework
        workflow_id = new_id("wf")
        self.store.update_build(
            build_id,
            status="building",
            framework_json=framework,
            workflow_id=workflow_id,
            workflow_version="1.0.0",
        )
        self._build_slots(build_id, framework["slots"])
        self._finalize_build(build_id)
        return self.store.get_build(build_id) or {}

    def rebuild_block(self, build_id: str, block_id: str, clarification: str) -> dict[str, Any]:
        build = self.store.get_build(build_id)
        if build is None:
            raise KeyError(build_id)
        framework = build.get("framework")
        if not framework:
            raise ValueError("build has no framework")
        slot = next((item for item in framework["slots"] if item["block_id"] == block_id), None)
        if slot is None:
            raise KeyError(block_id)
        self.store.upsert_build_block(build_id, slot["block_id"], "building")
        self._build_slot_safe(build_id, slot, clarification)
        self._finalize_build(build_id)
        self.store.add_audit(
            "block_rebuilt",
            f"Rebuilt block {block_id}",
            "user",
            workflow_id=build.get("workflow_id"),
            workflow_version=build.get("workflow_version"),
        )
        return self.store.get_build(build_id) or {}

    def approve(self, workflow_id: str, actor: str, approver: str) -> dict[str, Any]:
        manifest = self.store.get_workflow(workflow_id)
        if manifest is None:
            raise KeyError(workflow_id)
        if manifest["status"] not in {"pending_approval", "built"}:
            raise ValueError(f"workflow status {manifest['status']} cannot be approved")
        manifest["status"] = "published"
        report = self._validate(manifest)
        if not report.is_valid:
            raise ValueError("; ".join(str(err) for err in report.errors))
        self.store.save_workflow(manifest)
        self.store.add_audit(
            "approved",
            "Workflow published",
            actor,
            workflow_id=workflow_id,
            workflow_version=manifest["workflow_version"],
            approver=approver,
        )
        return manifest

    def update_block(
        self,
        workflow_id: str,
        block_id: str,
        instruction: str,
        actor: str,
    ) -> dict[str, Any]:
        current = self.store.get_workflow(workflow_id)
        if current is None:
            raise KeyError(workflow_id)
        if current["status"] != "published":
            raise ValueError("only a published workflow can be updated by conversation")
        workflow = workflow_from_dict(current)
        leaf = next((item for item, _ in iter_leaves(workflow.root) if item.block_id == block_id), None)
        if leaf is None:
            raise KeyError(block_id)
        slot = {
            "block_id": block_id,
            "kind": leaf.type,
            "input_schema": leaf.input_schema,
            "output_schema": leaf.output_schema,
            "provider_hint": getattr(leaf, "provider", ""),
            "tool_hint": getattr(leaf, "tool", ""),
            "clause": instruction,
        }
        built = self.builder.build(
            slot,
            clarification=instruction,
            providers=sorted(self.store.provider_ids()),
            tools=sorted(self.store.tool_ids()),
            tool_skills=load_skills_for_text(self.store, instruction),
        )
        if not built.success or built.definition is None:
            raise ValueError(built.error or "block update failed")
        new_block = dict(built.definition)
        new_block["block_version"] = bump_patch(leaf.block_version)
        replacement = type(leaf).model_validate(new_block)
        new_version = bump_patch(workflow.workflow_version)
        updated_root = replace_leaf(workflow.root, block_id, replacement)
        blocks = []
        for item in workflow.blocks:
            if item.block_id == block_id:
                blocks.append(item.model_copy(update={"block_version": new_block["block_version"]}))
            else:
                blocks.append(item)
        updated = workflow.model_copy(
            update={
                "workflow_version": new_version,
                "status": "published",
                "root": updated_root,
                "blocks": blocks,
            }
        )
        manifest = workflow_to_dict(updated)
        report = self._validate(manifest)
        if not report.is_valid:
            raise ValueError("; ".join(str(err) for err in report.errors))
        self.store.save_block(workflow_id, new_block, "published")
        self.store.save_workflow(manifest)
        self.store.add_audit(
            "block_updated",
            f"Updated block {block_id} by conversation",
            actor,
            workflow_id=workflow_id,
            workflow_version=new_version,
            diff={"before": leaf.model_dump(), "after": new_block, "previous_version": workflow.workflow_version},
        )
        return manifest

    def prepare_run(self, workflow_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        manifest = self.store.latest_published(workflow_id)
        if manifest is None:
            raise ValueError("workflow is not published")
        pinned = self._pin_subworkflows(manifest)
        payload = normalize_run_input(pinned, payload)
        run_id = new_id("run")
        record = {
            "run_id": run_id,
            "workflow_id": workflow_id,
            "workflow_version": manifest["workflow_version"],
            "temporal_workflow_id": f"{workflow_id}:{run_id}",
            "status": "running",
            "input": payload,
            "manifest": pinned,
        }
        self.store.save_run(record)
        self.store.add_audit(
            "run_started",
            f"Started run {run_id}",
            "user",
            workflow_id=workflow_id,
            workflow_version=manifest["workflow_version"],
        )
        return record

    def mark_run(self, run_id: str, status: str, result: dict[str, Any] | None = None) -> None:
        current = self.store.get_run(run_id)
        if current is None:
            raise KeyError(run_id)
        current["status"] = status
        current["result"] = result
        self.store.save_run(current)

    def diff_versions(self, workflow_id: str, left: str, right: str) -> dict[str, Any]:
        before = self.store.get_workflow(workflow_id, left)
        after = self.store.get_workflow(workflow_id, right)
        if before is None or after is None:
            raise KeyError(workflow_id)
        return {"before": before, "after": after}

    def _build_slots(self, build_id: str, slots: list[dict[str, Any]]) -> None:
        for slot in slots:
            self.store.upsert_build_block(build_id, slot["block_id"], "building")
        workers = max(1, len(slots))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(self._build_slot_safe, build_id, slot) for slot in slots]
            for future in futures:
                future.result()

    def _build_slot_safe(self, build_id: str, slot: dict[str, Any], clarification: str = "") -> None:
        try:
            self._build_slot(build_id, slot, clarification)
        except Exception as exc:  # noqa: BLE001 - keep sibling builders running
            self.store.upsert_build_block(
                build_id,
                slot["block_id"],
                "failed",
                error=str(exc),
                question=f"Block {slot.get('block_id')} could not be built. What should this block do?",
            )

    def _build_slot(self, build_id: str, slot: dict[str, Any], clarification: str = "") -> None:
        skill_text = " ".join(
            [
                str(slot.get("clause") or ""),
                clarification,
            ]
        )
        result = self.builder.build(
            slot,
            clarification=clarification,
            providers=sorted(self.store.provider_ids()),
            tools=sorted(self.store.tool_ids()),
            tool_skills=load_skills_for_text(self.store, skill_text),
        )
        if result.success and result.definition is not None:
            self.store.upsert_build_block(build_id, slot["block_id"], "built", result.definition)
            build = self.store.get_build(build_id) or {}
            self.store.save_block(build.get("workflow_id") or build_id, result.definition, "built")
        else:
            self.store.upsert_build_block(
                build_id,
                slot["block_id"],
                "failed",
                result.definition,
                error=result.error,
                question=result.question,
            )

    def _finalize_build(self, build_id: str) -> None:
        build = self.store.get_build(build_id)
        if build is None or not build.get("framework"):
            return
        failed = [item for item in build["blocks"] if item["status"] != "built"]
        if failed:
            self.store.update_build(
                build_id,
                status="needs_input",
                questions_json=[
                    {"block_id": item["block_id"], "question": item["question"], "error": item["error"]}
                    for item in failed
                ],
                errors_json=[item["error"] for item in failed],
            )
            return
        definitions = {item["block_id"]: item["definition"] for item in build["blocks"]}
        workflow = assemble_workflow(
            build["workflow_id"],
            build["framework"],
            definitions,
            workflow_version=build.get("workflow_version") or "1.0.0",
            status="pending_approval",
        )
        manifest = workflow_to_dict(workflow)
        report = self._validate(manifest)
        if not report.is_valid:
            self.store.update_build(
                build_id,
                status="failed",
                errors_json=[str(err) for err in report.errors],
            )
            return
        self.store.update_build(build_id, status="assembling", questions_json=[], errors_json=[])
        manifest["status"] = "pending_approval"
        self.store.save_workflow(manifest)
        self.store.update_build(build_id, status="pending_approval", questions_json=[], errors_json=[])
        self.store.add_audit(
            "build_completed",
            "Workflow assembled and awaiting sign-off",
            "system",
            workflow_id=manifest["workflow_id"],
            workflow_version=manifest["workflow_version"],
        )

    def _validate(self, manifest: dict[str, Any]):
        published = {
            item["workflow_id"]
            for item in self.store.list_workflows()
            if item["status"] == "published"
        }
        return validate_workflow(
            workflow_from_dict(manifest),
            providers=self.store.provider_ids(),
            tools=self.store.tool_ids(),
            published_ids=published,
        )

    def _pin_subworkflows(self, manifest: dict[str, Any]) -> dict[str, Any]:
        pinned = json.loads(json.dumps(manifest))

        def walk(node: dict[str, Any]) -> None:
            kind = node.get("type")
            if kind == "subworkflow":
                child = self.store.latest_published(node["workflow"])
                if child is None:
                    raise ValueError(f"sub-workflow {node['workflow']} is not published")
                node["manifest"] = self._pin_subworkflows(child)
                node["workflow_version"] = child["workflow_version"]
            elif kind == "sequence":
                for step in node.get("steps") or []:
                    walk(step)
            elif kind == "parallel":
                for branch in node.get("branches") or []:
                    walk(branch)
            elif kind == "condition":
                walk(node["true_branch"])
                walk(node["false_branch"])
            elif kind == "loop":
                walk(node["body"])

        walk(pinned["root"])
        return pinned
