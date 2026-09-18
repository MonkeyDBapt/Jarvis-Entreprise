"""Safe arithmetic capability for JARVIS Enterprise."""

from __future__ import annotations

import ast
import operator
from typing import Final


_BINARY_OPERATORS: Final = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPERATORS: Final = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def execute_calculator(expression: object) -> float | int:
    """Evaluate a bounded arithmetic expression without executing Python code."""
    if not isinstance(expression, str) or not expression.strip():
        raise TypeError("calculator payload must be a non-empty string")
    if len(expression) > 256:
        raise ValueError("calculator expression is too long")

    tree = ast.parse(expression, mode="eval")
    result = _evaluate(tree.body)
    if isinstance(result, complex):
        raise ValueError("complex results are not supported")
    return result


def _evaluate(node: ast.AST) -> float | int:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        if isinstance(node.value, bool):
            raise ValueError("boolean values are not supported")
        if abs(node.value) > 1_000_000_000:
            raise ValueError("numeric literal is outside the safe range")
        return node.value

    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
        return _UNARY_OPERATORS[type(node.op)](_evaluate(node.operand))

    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
        left = _evaluate(node.left)
        right = _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("exponent is outside the safe range")
        result = _BINARY_OPERATORS[type(node.op)](left, right)
        if abs(result) > 1_000_000_000_000:
            raise ValueError("result is outside the safe range")
        return result

    raise ValueError("unsupported calculator expression")
