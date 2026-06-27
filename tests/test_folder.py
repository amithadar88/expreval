import pytest
from expreval.parser import parse
from expreval.folder import fold
from expreval.ast_nodes import Literal, Var, BinaryOp, Call, Ternary
from expreval.errors import ParseError


def test_folds_pure_arithmetic_to_literal():
    assert fold(parse("2 + 3 * 4")) == Literal(14)


def test_folds_function_call_with_constants():
    assert fold(parse("max(2, 3)")) == Literal(3)
    assert fold(parse("sqrt(16) + 1")) == Literal(5.0)


def test_does_not_fold_subtree_with_variable():
    folded = fold(parse("x + 2 * 3"))
    # 2*3 folds to 6, but x + 6 stays a BinaryOp
    assert folded == BinaryOp("+", Var("x"), Literal(6))


def test_partial_fold_inside_call():
    folded = fold(parse("max(x, 1 + 1)"))
    assert folded == Call("max", (Var("x"), Literal(2)))


def test_folds_constant_string_concat():
    assert fold(parse('"a" + "b"')) == Literal("ab")


def test_folds_constant_comparison_and_logic():
    assert fold(parse("2 > 1 and 3 == 3")) == Literal(True)


def test_constant_division_by_zero_becomes_parse_error():
    with pytest.raises(ParseError, match="zero"):
        fold(parse("1 / 0"))


def test_constant_type_error_becomes_parse_error():
    with pytest.raises(ParseError, match="(?i)require|type"):
        fold(parse('"a" + 1'))


def test_ternary_with_constant_cond_folds_whole():
    assert fold(parse("2 > 1 ? 10 : 20")) == Literal(10)


def test_non_builtin_call_with_constant_args_is_not_folded():
    # 'custom' is not a built-in; even with all-constant args it must stay a Call
    # (the folder can't assume a caller-registered function is pure).
    assert fold(parse("custom(2, 3)")) == Call("custom", (Literal(2), Literal(3)))
