import pytest
from expreval import Engine, ParseError, EvaluationError


def test_basic_evaluate():
    e = Engine()
    assert e.evaluate("2 + 3 * (x - 1)", {"x": 4}) == 11


def test_evaluate_without_variables():
    e = Engine()
    assert e.evaluate("1 + 2") == 3


def test_same_expression_is_cached():
    e = Engine()
    e.evaluate("a + b", {"a": 1, "b": 2})
    assert e.cache_size == 1
    e.evaluate("a + b", {"a": 5, "b": 6})  # reused, not re-added
    assert e.cache_size == 1


def test_cache_eviction_fifo():
    e = Engine(cache_maxsize=2)
    e.evaluate("1 + 1", {})
    e.evaluate("2 + 2", {})
    assert e.cache_size == 2
    e.evaluate("3 + 3", {})  # evicts "1 + 1"
    assert e.cache_size == 2


def test_parse_error_propagates():
    e = Engine()
    with pytest.raises(ParseError):
        e.evaluate("2 +", {})


def test_evaluation_error_propagates():
    e = Engine()
    with pytest.raises(EvaluationError):
        e.evaluate("missing + 1", {})


def test_constant_folding_applied():
    e = Engine()
    # constant fold means division-by-zero surfaces at parse time
    with pytest.raises(ParseError):
        e.evaluate("1 / 0", {})


def test_clear_cache():
    e = Engine()
    e.evaluate("1 + 1", {})
    e.clear_cache()
    assert e.cache_size == 0


def test_caller_registered_function():
    e = Engine(functions={"double": lambda x: x * 2})
    assert e.evaluate("double(a) + 1", {"a": 20}) == 41


def test_unknown_function_is_evaluation_error():
    e = Engine()
    with pytest.raises(EvaluationError):
        e.evaluate("nope(1)", {})


def test_cannot_override_builtin():
    with pytest.raises(ValueError, match="built-in"):
        Engine(functions={"max": lambda *a: 0})


def test_user_function_runs_every_eval_not_folded():
    calls = {"n": 0}

    def tick():
        calls["n"] += 1
        return calls["n"]

    e = Engine(functions={"tick": tick})
    assert e.evaluate("tick() + 0", {}) == 1
    assert e.evaluate("tick() + 0", {}) == 2  # AST cached, but tick re-runs each eval
    assert calls["n"] == 2
