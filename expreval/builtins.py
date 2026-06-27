import math
from expreval.errors import EvaluationError


def _validated(name, fn, min_arity, max_arity):
    """Build (once) a wrapper enforcing arity + numeric/non-null args."""
    def wrapper(args):
        n = len(args)
        if n < min_arity or (max_arity is not None and n > max_arity):
            bound = min_arity if max_arity == min_arity else f"{min_arity}..{max_arity or '∞'}"
            raise EvaluationError(f"{name}: wrong number of arguments (got {n}, expected {bound})")
        for a in args:
            if a is None:
                raise EvaluationError(f"{name}: argument is null")
            if isinstance(a, bool) or not isinstance(a, (int, float)):
                raise EvaluationError(f"{name}: argument must be numeric, got {a!r}")
        return fn(*args)
    return wrapper


# (callable, min_arity, max_arity); max_arity None means variadic. fn(*args) splats,
# so min(*[4,2,9]) == min(4,2,9) and round(*[x, 2]) == round(x, 2).
_SPECS = {
    "abs":   (abs, 1, 1),
    "sqrt":  (math.sqrt, 1, 1),
    "floor": (math.floor, 1, 1),
    "ceil":  (math.ceil, 1, 1),
    "pow":   (pow, 2, 2),
    "round": (round, 1, 2),
    "min":   (min, 2, None),
    "max":   (max, 2, None),
}

DEFAULT_FUNCTIONS = {
    name: _validated(name, fn, lo, hi) for name, (fn, lo, hi) in _SPECS.items()
}


def make_user_function(name, fn):
    """Wrap a caller callable so its failures surface as EvaluationError."""
    def wrapper(args):
        try:
            return fn(*args)
        except EvaluationError:
            raise
        except Exception as exc:  # noqa: BLE001 — contain third-party callables
            raise EvaluationError(f"{name}: {exc}") from exc
    return wrapper


def resolve(name, functions):
    fn = functions.get(name)
    if fn is None:
        raise EvaluationError(f"Unknown function {name!r}")
    return fn


def call_builtin(name, args):
    """Test convenience: resolve against the default registry and call."""
    return resolve(name, DEFAULT_FUNCTIONS)(args)
