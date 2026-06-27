import pytest
from expreval.builtins import (
    call_builtin, resolve, make_user_function, DEFAULT_FUNCTIONS,
)
from expreval.errors import EvaluationError


def test_basic_math():
    assert call_builtin("abs", [-3]) == 3
    assert call_builtin("min", [4, 2, 9]) == 2
    assert call_builtin("max", [4, 2, 9]) == 9
    assert call_builtin("sqrt", [9]) == 3.0
    assert call_builtin("pow", [2, 10]) == 1024
    assert call_builtin("floor", [2.9]) == 2
    assert call_builtin("ceil", [2.1]) == 3


def test_round_one_and_two_args():
    # NB: avoid round(2.345, 2) — float repr makes it 2.34, not 2.35 (flaky).
    assert call_builtin("round", [2.4]) == 2
    assert call_builtin("round", [3.14159, 2]) == 3.14


def test_unknown_function_raises():
    with pytest.raises(EvaluationError, match="Unknown function"):
        call_builtin("nope", [1])


def test_wrong_arity_raises():
    with pytest.raises(EvaluationError, match="argument"):
        call_builtin("sqrt", [1, 2])
    with pytest.raises(EvaluationError, match="argument"):
        call_builtin("min", [1])


def test_null_argument_raises():
    with pytest.raises(EvaluationError, match="null"):
        call_builtin("abs", [None])


def test_non_numeric_argument_raises():
    with pytest.raises(EvaluationError, match="numeric"):
        call_builtin("abs", ["x"])


def test_user_function_via_registry():
    registry = {**DEFAULT_FUNCTIONS, "double": make_user_function("double", lambda x: x * 2)}
    assert resolve("double", registry)([21]) == 42


def test_user_function_exception_becomes_evaluation_error():
    boom = make_user_function("boom", lambda: 1 / 0)
    with pytest.raises(EvaluationError, match="boom"):
        boom([])
