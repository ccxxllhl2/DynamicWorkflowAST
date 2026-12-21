"""Deterministic condition evaluation. No eval(), no I/O."""

from __future__ import annotations

import ast
import operator
from typing import Any

_BINOPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
}
_BOOLOPS = {ast.And: all, ast.Or: any}


def evaluate(expression: str, context: dict[str, Any]) -> bool:
    tree = ast.parse(expression, mode="eval")
    return bool(_eval(tree.body, context))


def _eval(node: ast.AST, context: dict[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id == "true":
            return True
        if node.id == "false":
            return False
        if node.id not in context:
            raise ValueError(f"unknown name: {node.id}")
        return context[node.id]
    if isinstance(node, ast.Attribute):
        value = _eval(node.value, context)
        if isinstance(value, dict) and node.attr in value:
            return value[node.attr]
        raise ValueError(f"unknown attribute: {node.attr}")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _eval(node.operand, context)
    if isinstance(node, ast.BoolOp) and type(node.op) in _BOOLOPS:
        return _BOOLOPS[type(node.op)](_eval(item, context) for item in node.values)
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _BINOPS:
        left = _eval(node.left, context)
        right = _eval(node.comparators[0], context)
        return _BINOPS[type(node.ops[0])](left, right)
    raise ValueError(f"unsupported expression: {expression_fragment(node)}")


def expression_fragment(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)
