from expreval.ast_nodes import (
    Literal, Var, UnaryOp, BinaryOp, LogicalOp, Not, Ternary, Call,
)
from expreval.builtins import DEFAULT_FUNCTIONS, resolve
from expreval.errors import EvaluationError

_ORDER = {
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _describe(node):
    # Used to name the offending operand in null errors.
    return f"variable {node.name!r}" if isinstance(node, Var) else "value"


def _require_non_null(value, node):
    if value is None:
        raise EvaluationError(f"{_describe(node)} is null/undefined")
    return value


def evaluate_node(node, variables, functions=DEFAULT_FUNCTIONS):
    t = type(node)

    if t is Literal:
        return node.value

    if t is Var:
        return variables.get(node.name)

    if t is UnaryOp:  # only "-"
        val = evaluate_node(node.operand, variables, functions)
        _require_non_null(val, node.operand)
        if not _is_number(val):
            raise EvaluationError(f"unary '-' requires a number, got {val!r}")
        return -val

    if t is Not:
        return not evaluate_node(node.operand, variables, functions)

    if t is LogicalOp:
        left = evaluate_node(node.left, variables, functions)
        if node.op == "and":
            return evaluate_node(node.right, variables, functions) if left else left
        else:  # or
            return left if left else evaluate_node(node.right, variables, functions)

    if t is Ternary:
        cond = evaluate_node(node.cond, variables, functions)
        return (evaluate_node(node.then, variables, functions) if cond
                else evaluate_node(node.otherwise, variables, functions))

    if t is Call:
        args = [evaluate_node(a, variables, functions) for a in node.args]
        return resolve(node.name, functions)(args)

    if t is BinaryOp:
        op = node.op
        left = evaluate_node(node.left, variables, functions)
        right = evaluate_node(node.right, variables, functions)

        if op == "==":
            return left == right
        if op == "!=":
            return left != right

        if op in _ORDER:
            _require_non_null(left, node.left)
            _require_non_null(right, node.right)
            return _ORDER[op](left, right)

        # arithmetic
        _require_non_null(left, node.left)
        _require_non_null(right, node.right)
        if op == "+":
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if _is_number(left) and _is_number(right):
                return left + right
            raise EvaluationError(
                f"'+' type mismatch: requires two numbers or two strings, got "
                f"{type(left).__name__} and {type(right).__name__}"
            )
        # -, *, / require numbers
        if not (_is_number(left) and _is_number(right)):
            raise EvaluationError(
                f"'{op}' type mismatch: requires numbers, got "
                f"{type(left).__name__} and {type(right).__name__}"
            )
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "/":
            if right == 0:
                raise EvaluationError("division by zero")
            return left / right

    raise EvaluationError(f"Cannot evaluate node {node!r}")
