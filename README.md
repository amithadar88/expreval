# expreval

A thread-safe Python library that evaluates string expressions such as
`2 + 3 * (x - 1)` against a caller-supplied set of named variables. Built for
high-scale, repeated evaluation: parsed expression trees are **cached** and
reused, and constant subexpressions are **folded** away at parse time.

- Pure standard library (no runtime dependencies), Python 3.9+.
- Arithmetic, comparison, logical (`and`/`or`/`not`), ternary, strings, booleans, null.
- Built-in math functions plus a per-engine registry for your own functions.
- Loud, named errors on null misuse — no silent coercion to `0`.

## Install

```bash
pip install -e .
```

Run the tests with:

```bash
pip install -e ".[test]"
python -m pytest
```

## Quickstart

```python
from expreval import Engine

engine = Engine()

engine.evaluate("2 + 3 * (x - 1)", {"x": 4})        # -> 11
engine.evaluate("x > 0 ? 'pos' : 'neg'", {"x": 5})  # -> 'pos'
engine.evaluate("max(2, 3) + sqrt(16)")             # -> 7.0
```

`evaluate(expression, variables=None)` returns the result. `variables` is an
optional `dict`; any name not present is treated as `null` (see
[Null semantics](#null-semantics)).

## Supported language

### Operators, lowest to highest precedence

| Precedence | Operators                | Notes                                  |
|-----------:|--------------------------|----------------------------------------|
| 1 (lowest) | `cond ? a : b`           | ternary, right-associative             |
| 2          | `or`                     | logical OR, short-circuit              |
| 3          | `and`                    | logical AND, short-circuit             |
| 4          | `not x`                  | logical NOT (unary)                    |
| 5          | `==`, `!=`               | equality                               |
| 6          | `<`, `<=`, `>`, `>=`     | ordering comparison                    |
| 7          | `+`, `-`                 | additive (`+` also concatenates strings) |
| 8          | `*`, `/`                 | multiplicative (`/` is true division)  |
| 9 (highest)| `-x`                     | unary minus                            |
|            | `( ... )`                | grouping                               |

Word operators `and` / `or` / `not` are used — not `&&` / `||` / `!`.

### Literals

- **Numbers** — integers (`2`) and floats (`2.5`, `3e2`). Numeric promotion
  follows Python (`10 / 4 == 2.5`).
- **Strings** — single- or double-quoted: `"hello"`, `'hello'`.
- **Booleans** — `true`, `false`.
- **Null** — `null`.

### Variables

Bare identifiers (`x`, `my_var`) resolve against the `variables` dict passed to
`evaluate`. Each call may supply different values for the same expression.

### Built-in functions

Always available: `abs`, `min`, `max`, `round`, `sqrt`, `pow`, `floor`, `ceil`.

```python
engine.evaluate("min(a, b, 3)", {"a": 1, "b": 2})  # -> 1
engine.evaluate("round(3.14159, 2)")               # -> 3.14
engine.evaluate("floor(2.9)")                       # -> 2
```

Built-ins reject `null` and non-numeric arguments, and enforce arity.

### Registering your own functions

This is how you "define and use functions inside expressions": define the
function once in Python and inject it; expressions then call it by name.

```python
engine = Engine(functions={"double": lambda x: x * 2})
engine.evaluate("double(a) + 1", {"a": 20})  # -> 41

engine = Engine(functions={
    "discount": lambda price, pct: price * (1 - pct / 100),
})
engine.evaluate("discount(p, 10)", {"p": 200})  # -> 180.0
```

The registry is fixed at construction and read-only afterward, so it is safe to
share an `Engine` across threads. A registered name **must not collide with a
built-in** — `Engine(functions={"max": ...})` raises `ValueError`. (This keeps
constant folding sound: folding assumes built-in names refer to the built-in
implementation.) Any exception raised inside your function is caught and
re-raised as an `EvaluationError` naming the function, so a third-party callable
can never leak an arbitrary exception type through the engine.

## Null semantics

A variable missing from `variables` is treated exactly like an explicit `null`.

- **Allowed** with `==` / `!=`, as a ternary condition, and with `and` / `or`:

  ```python
  engine.evaluate("x == null ? 0 : x", {})  # -> 0  (x is missing)
  ```

- **A loud error** in arithmetic (`+ - * /`) or ordering (`< <= > >=`). The
  `EvaluationError` names the offending variable instead of silently coercing
  to `0`:

  ```python
  engine.evaluate("missing + 1", {})  # raises EvaluationError naming 'missing'
  ```

This is deliberate: silent coercion hides bugs ("my expression always evaluates
to 0"); a specific named error surfaces them.

## Logical operator return values

`and` / `or` follow Python truthiness and **return one of their operands**, not
a coerced boolean. Both short-circuit.

```python
engine.evaluate("3 and 4")    # -> 4   (left truthy -> returns right)
engine.evaluate("0 or 'x'")   # -> 'x' (left falsy  -> returns right)
```

`not` always returns a real `bool`. Falsy values are Python's: `0`, `0.0`, `""`,
`false`, and `null`; everything else is truthy. This is a common source of
"surprising" results, so it is called out here.

## Strings

String literals, `+` concatenation of two strings, and `==` / `!=` comparison
are supported. There is **no** implicit string↔number coercion:

```python
engine.evaluate("first + last", {"first": "a", "last": "b"})  # -> 'ab'
engine.evaluate("name + 1", {"name": "a"})  # raises EvaluationError (type mismatch)
```

(A *constant* type mismatch like `'"a" + 1'` is caught earlier, at parse time, by
constant folding — it raises `ParseError`. See
[Caching & constant folding](#caching--constant-folding).)

## Caching & constant folding

- The parsed, constant-folded AST is cached keyed by the raw expression string
  (not the result — the same expression runs against different variables).
- Constant subexpressions are evaluated once at parse time: `2 + 3 * 4` becomes
  the literal `14`; `max(2, 3)` becomes `3`. Only **built-ins** are folded
  (assumed pure); caller-registered functions are never folded and run on every
  evaluation.
- A constant error is reported at parse time: `1 / 0` raises `ParseError`.
- The cache is bounded (`cache_maxsize`, default 1024) with FIFO eviction.
  `engine.cache_size` and `engine.clear_cache()` are available for ops/tests.

## Thread safety

`evaluate()` is safe to call concurrently from many threads with no external
synchronization. Cache hits read the cache lock-free; a brief lock is taken only
to insert a newly parsed expression.

> **GIL caveat.** "Thread-safe" here means *correctness under concurrency*, not
> parallel speedup. Under CPython's GIL, CPU-bound evaluation does not run in
> parallel across threads, so horizontal scale comes from multiple
> processes/workers, each with its own warm cache. The lock-free read path also
> relies on the GIL; a free-threaded (PEP 703) build would need a lock or a
> concurrent map.

## Errors

All derive from `ExprError`, so you can catch broadly or specifically:

- **`ParseError`** — lexing/parsing syntax errors and constant-fold-time errors
  (e.g. constant `1 / 0`). Raised on first parse; cached reuse does not re-raise.
- **`EvaluationError`** — runtime errors: null/missing variable in arithmetic or
  ordering, division by zero with a variable operand, type mismatch
  (e.g. `name + 1` where `name` is a string), unknown function, wrong built-in
  arity, or an exception from a caller-registered function. (The same error on
  all-constant operands is reported earlier as `ParseError` by constant folding.)

```python
from expreval import Engine, ParseError, EvaluationError
```

## Public API

```python
Engine(cache_maxsize: int = 1024, functions: dict | None = None)
engine.evaluate(expression: str, variables: dict | None = None) -> Any
engine.cache_size           # int, current number of cached ASTs
engine.clear_cache()        # drop all cached ASTs
```
