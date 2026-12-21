"""Provider and tool invocation used by Temporal activities."""

from __future__ import annotations

import ast
import operator
from typing import Any, Callable

from agentir.providers.local import LOCAL_PROVIDERS, invoke_local

ExternalInvoker = Callable[[str, str, dict[str, Any]], dict[str, Any]]

_SAFE_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


class ProviderRegistry:
    def __init__(self) -> None:
        self._external: dict[str, ExternalInvoker] = {}

    def register_external(self, provider_id: str, invoker: ExternalInvoker) -> None:
        self._external[provider_id] = invoker

    def ids(self) -> set[str]:
        return set(LOCAL_PROVIDERS) | set(self._external)

    def invoke(self, provider_id: str, instruction: str, payload: dict[str, Any]) -> dict[str, Any]:
        if provider_id in LOCAL_PROVIDERS:
            return invoke_local(provider_id, instruction, payload)
        invoker = self._external.get(provider_id)
        if invoker is None:
            raise ValueError(f"provider '{provider_id}' is not registered")
        return invoker(provider_id, instruction, payload)


def run_tool(tool_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    if tool_id != "calculator":
        raise ValueError(f"tool '{tool_id}' is not registered")
    expression = str(payload.get("expression") or "")
    return {"result": _safe_calc(expression)}


def _safe_calc(expression: str) -> float:
    tree = ast.parse(expression, mode="eval")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
            return float(_SAFE_BINOPS[type(node.op)](_eval(node.left), _eval(node.right)))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -_eval(node.operand)
        raise ValueError("calculator only accepts arithmetic expressions")

    return _eval(tree.body)


TOOL_IDS = {"calculator"}
