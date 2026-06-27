from expreval.ast_nodes import (
    Literal, Var, UnaryOp, BinaryOp, LogicalOp, Not, Ternary, Call,
)
from expreval.evaluator import evaluate_node
from expreval.builtins import DEFAULT_FUNCTIONS
from expreval.errors import EvaluationError, ParseError

import logging

log = logging.getLogger(__name__)  # silent by default; enable via logging config

_EMPTY: dict = {}


def _as_literal(node):
    """Evaluate a fully-constant node to a Literal, turning runtime errors
    into ParseErrors since they are statically determinable."""
    try:
        lit = Literal(evaluate_node(node, _EMPTY))
    except EvaluationError as e:
        raise ParseError(str(e)) from e
    log.debug("constant-fold %r -> %r", node, lit.value)
    return lit


def fold(node):
    t = type(node)

    if t is Literal:
        return node
    if t is Var:
        return node

    if t is UnaryOp:
        operand = fold(node.operand)
        rebuilt = UnaryOp(node.op, operand)
        if isinstance(operand, Literal):
            return _as_literal(rebuilt)
        return rebuilt

    if t is Not:
        operand = fold(node.operand)
        rebuilt = Not(operand)
        if isinstance(operand, Literal):
            return _as_literal(rebuilt)
        return rebuilt

    if t in (BinaryOp, LogicalOp):
        left = fold(node.left)
        right = fold(node.right)
        rebuilt = t(node.op, left, right)
        if isinstance(left, Literal) and isinstance(right, Literal):
            return _as_literal(rebuilt)
        return rebuilt

    if t is Ternary:
        cond = fold(node.cond)
        then = fold(node.then)
        otherwise = fold(node.otherwise)
        if isinstance(cond, Literal):
            # cond is constant: collapse to the chosen branch (already folded)
            return then if cond.value else otherwise
        return Ternary(cond, then, otherwise)

    if t is Call:
        args = tuple(fold(a) for a in node.args)
        rebuilt = Call(node.name, args)
        # Only built-ins are assumed pure and therefore foldable.
        if node.name in DEFAULT_FUNCTIONS and all(isinstance(a, Literal) for a in args):
            return _as_literal(rebuilt)
        return rebuilt

    raise ParseError(f"Cannot fold node {node!r}")
