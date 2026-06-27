import pytest
from expreval.parser import parse
from expreval.evaluator import evaluate_node
from expreval.errors import EvaluationError


def ev(expr, **vars):
    return evaluate_node(parse(expr), vars)


def test_arithmetic():
    assert ev("2 + 3 * 4") == 14
    assert ev("(2 + 3) * 4") == 20
    assert ev("10 / 4") == 2.5
    assert ev("-x + 1", x=5) == -4


def test_variable_lookup():
    assert ev("x * y", x=3, y=4) == 12


def test_comparison_and_logic():
    assert ev("x > 0 and x < 10", x=5) is True
    assert ev("x > 0 or false", x=-1) is False
    assert ev("not (x == 0)", x=1) is True


def test_ternary():
    assert ev("x > 0 ? 'pos' : 'neg'", x=3) == "pos"
    assert ev("x > 0 ? 'pos' : 'neg'", x=-3) == "neg"


def test_string_concat_and_equality():
    assert ev('"a" + "b"') == "ab"
    assert ev('"a" == "a"') is True
    assert ev('"a" != "b"') is True


def test_builtin_calls():
    assert ev("max(a, b, 3)", a=1, b=2) == 3
    assert ev("sqrt(x)", x=16) == 4.0


def test_null_equality_is_total():
    assert ev("x == null", x=None) is True
    assert ev("missing == null") is True   # missing var -> null
    assert ev("x != null", x=5) is True


def test_null_in_arithmetic_raises_naming_var():
    with pytest.raises(EvaluationError, match="missing"):
        ev("missing + 1")


def test_null_in_ordering_raises():
    with pytest.raises(EvaluationError, match="null"):
        ev("x < 1", x=None)


def test_division_by_zero_raises():
    with pytest.raises(EvaluationError, match="zero"):
        ev("1 / x", x=0)


def test_string_plus_number_raises():
    with pytest.raises(EvaluationError, match="(?i)type|mix|concat"):
        ev('"a" + 1')


def test_ternary_short_circuits_bad_branch():
    # untaken branch (missing + 1) must not be evaluated
    assert ev("true ? 1 : missing + 1") == 1
