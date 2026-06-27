# expreval — Write-up

## Approach

A classic, staged interpreter pipeline, each stage independently testable:

**Lexer → recursive-descent Parser → constant-folding pass → AST cache → tree-walking Evaluator.**

`Engine.evaluate(expr, variables)` looks the expression up in a cache; on a miss
it lexes, parses, and constant-folds once, stores the folded AST, then walks that
AST against the per-call `variables`.

- **Recursive descent** was chosen over a parser generator because the grammar is
  small and the precedence ladder maps directly to one function per level —
  readable, dependency-free, and easy to test.
- **Cache the folded AST, not results.** The same expression is evaluated against
  different variables every call, so results aren't reusable — but the parsed tree
  is. This "parse once, evaluate many" cache is the load-bearing optimization for
  the "millions of evaluations of similar expressions" target. Constant folding
  (`2 + 3 * 4` → `14`, `max(2,3)` → `3`) is a secondary win layered on top.
- **Lock-free reads.** Cache hits read a plain `dict` with no lock (safe under the
  GIL); a short `threading.Lock` is taken only to insert a freshly parsed tree and
  evict (FIFO) when over capacity. Parsing/evaluation never hold the lock.

## Human vs AI decisions

**Human (judgment / design):**
- **Language:** Python.
- **Null semantics** — missing var == `null`; usable in `==`/`!=`/ternary/`and`/`or`,
  but a *loud, named* `EvaluationError` when used in arithmetic or ordering. The
  deliberate opposite of silent coercion to `0`.
- **Caching design** — lock-free reads + brief lock on miss; FIFO-approximate
  eviction instead of strict LRU (LRU would mutate shared state on every read,
  forcing a lock on the hot path).
- **The GIL assumption** — "thread-safe" = correctness, not parallel throughput;
  real scale is multi-process. Stated explicitly rather than implied.
- **"Define functions" = a function registry** (`Engine(functions={...})`) rather
  than in-expression `let`/`fn` lambda syntax — see below.
- **Forbidding built-in overrides** so constant folding of built-in names stays
  sound (folding assumes built-in semantics).

**AI (execution under that direction):** boilerplate (dataclasses, token/enum
tables), the per-precedence-level parser methods, test scaffolding, and turning
the design into a step-by-step TDD plan.

## Vague points, and how they were decided

- **"Null and undefined handled throughout"** — missing == `null`; allowed in
  equality/ternary/logical; error (naming the variable) in arithmetic/ordering.
- **String scope** — literals, `+` concatenation, `==`/`!=`. No string functions,
  no implicit string↔number coercion (`"a" + 1` is an error).
- **"Define and use variables inside expressions"** — caller-supplied `variables`
  dict. Each expression *is itself* a computed-variable definition; the host app
  composes them.
- **"Define and use functions inside expressions"** — read as a caller-registered
  **function registry**: define once in Python, call by name from expressions.
  This matches the product (define-once, reuse across many expressions) at a
  fraction of the cost. The most literal reading — in-expression `let x = … in …`
  and `fn(x) -> …` lambdas — was considered and **deferred**: it turns the
  evaluator into a small interpreter with a lexical-scope environment chain,
  generalizes `Call` from a name to any callee, adds grammar, and disables folding
  for bound subtrees — too much for a tight build.
- **`and`/`or` return an operand** (Python truthiness), not a coerced bool;
  documented because it surprises people.

## Library description

`pip install -e .`, then:

```python
from expreval import Engine
e = Engine(functions={"double": lambda x: x * 2})
e.evaluate("x > 0 ? double(x) : 0", {"x": 5})   # -> 10
```

Supports arithmetic, comparison, logical (`and`/`or`/`not`), ternary, strings,
booleans, null, and built-in + caller-registered functions. Thread-safe,
auto-caching, with constant folding. Errors are `ParseError` (syntax / constant
errors) and `EvaluationError` (runtime), both under `ExprError`. See `README.md`
for the full reference.
