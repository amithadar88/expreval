import pytest
from expreval.parser import parse
from expreval.ast_nodes import (
    Literal, Var, UnaryOp, BinaryOp, LogicalOp, Not, Ternary, Call,
)
from expreval.errors import ParseError


def test_precedence_mul_over_add():
    # 2 + 3 * 4  ->  2 + (3 * 4)
    assert parse("2 + 3 * 4") == BinaryOp(
        "+", Literal(2), BinaryOp("*", Literal(3), Literal(4))
    )


def test_parentheses_override_precedence():
    assert parse("(2 + 3) * 4") == BinaryOp(
        "*", BinaryOp("+", Literal(2), Literal(3)), Literal(4)
    )


def test_left_associative_subtraction():
    # 10 - 3 - 2 -> (10 - 3) - 2
    assert parse("10 - 3 - 2") == BinaryOp(
        "-", BinaryOp("-", Literal(10), Literal(3)), Literal(2)
    )


def test_unary_minus():
    assert parse("-x") == UnaryOp("-", Var("x"))


def test_logical_and_or_precedence():
    # a or b and c -> a or (b and c)
    assert parse("a or b and c") == LogicalOp(
        "or", Var("a"), LogicalOp("and", Var("b"), Var("c"))
    )


def test_not_binds_tighter_than_and():
    # not a and b -> (not a) and b
    assert parse("not a and b") == LogicalOp("and", Not(Var("a")), Var("b"))


def test_comparison_and_equality():
    assert parse("x < 1 == false") == BinaryOp(
        "==", BinaryOp("<", Var("x"), Literal(1)), Literal(False)
    )


def test_ternary_right_associative():
    # a ? b : c ? d : e -> a ? b : (c ? d : e)
    assert parse("a ? b : c ? d : e") == Ternary(
        Var("a"), Var("b"), Ternary(Var("c"), Var("d"), Var("e"))
    )


def test_function_call_with_args():
    assert parse("max(a, 2)") == Call("max", (Var("a"), Literal(2)))


def test_call_no_args():
    assert parse("foo()") == Call("foo", ())


def test_string_literal():
    assert parse('"hi"') == Literal("hi")


def test_trailing_tokens_raise():
    with pytest.raises(ParseError, match="Unexpected"):
        parse("2 3")


def test_missing_rparen_raises():
    with pytest.raises(ParseError, match="Expected"):
        parse("(2 + 3")
