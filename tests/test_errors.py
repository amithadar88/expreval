import pytest
from expreval import ExprError, ParseError, EvaluationError


def test_exception_hierarchy():
    assert issubclass(ParseError, ExprError)
    assert issubclass(EvaluationError, ExprError)
    assert issubclass(ExprError, Exception)


def test_errors_carry_message():
    with pytest.raises(ParseError, match="boom"):
        raise ParseError("boom")
