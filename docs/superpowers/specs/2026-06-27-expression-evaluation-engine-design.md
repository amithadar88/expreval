# Expression Evaluation Engine — Design Spec

**Date:** 2026-06-27
**Language:** Python
**Status:** Approved, ready for implementation planning

## 1. Purpose

A standalone, open-sourceable Python library that evaluates string expressions such as
`2 + 3 * (x - 1)` against a caller-supplied set of named variables. Intended to run at
very high scale (millions of evaluations per second) where the same or similar
expressions recur constantly. Other backend teams will pull it as a dependency, so the
public surface must be small, stable, and thread-safe.

Two performance ideas are central to the design:

1. **Parse once, evaluate many** — parsed/compiled expression trees are cached and reused
   across evaluations.
2. **Constant folding at parse time** — any subtree with all-constant operands is
   collapsed into a single literal during parsing, so it is never recomputed at
   evaluation time.

## 2. Supported language

### Operators (by precedence, lowest to highest)
- Ternary: `cond ? a : b`
- Logical OR: `or`
- Logical AND: `and`
- Logical NOT (unary): `not`
- Equality: `==`, `!=`
- Comparison: `<`, `<=`, `>`, `>=`
- Additive: `+`, `-`
- Multiplicative: `*`, `/`
- Unary minus: `-x`
- Grouping: `( ... )`

Word operators `and` / `or` / `not` are used (not `&&` / `||` / `!`) to match the
assignment wording ("conditional operators like: ternary if, and, or").

### Literals
- Numbers: integer and float forms (`2`, `2.0`, `3.14`). Numeric behavior follows
  Python's own promotion rules; `/` is true division. No separate integer-division
  operator (not in spec).
- Strings: single- or double-quoted (`"hello"`, `'hello'`).
- Booleans: `true`, `false`.
- Null: `null`.

### Variables
Bare identifiers (`x`, `my_var`), resolved against a caller-supplied dict at evaluation
time.

### Functions
Built-ins only: `abs`, `min`, `max`, `round`, `sqrt`, `pow`, `floor`, `ceil`.
No user-registered custom functions (deliberately out of scope; see §8).

### Strings
- String literals.
- `+` concatenates two strings.
- `==` / `!=` compare strings.
- No string functions, and no implicit string↔number coercion (`"a" + 1` is an error).

## 3. Null / missing-variable semantics

This is the most underspecified requirement in the assignment ("Null and undefined
values are handled throughout evaluation"). Decisions:

- **No upfront validation.** The engine does not pre-scan an expression for unknown
  variables. Evaluation proceeds and deals with nulls as they arise.
- **Missing == null.** A variable absent from the supplied `variables` dict is treated
  as `null`, identical to a variable explicitly bound to `null`.
- **Null is a legitimate, testable value.** It may be used with `==` / `!=`, as a
  ternary condition, and with `and` / `or` without error (e.g. `x == null ? 0 : x`).
- **Null in an undefined operation is a loud error.** Using `null` (including a missing
  variable) in arithmetic (`+ - * /`) or ordering comparisons (`< <= > >=`) raises a
  clear `EvaluationError` that names the offending variable, rather than silently
  coercing to `0` or propagating null.

Rationale: this is the deliberate opposite of the "my expression always evaluates to 0
and it makes no sense" failure mode in the assignment's design question. Silent coercion
hides bugs; a specific, named error surfaces them.

## 4. Architecture

Pipeline, each stage independently testable:

1. **Lexer** — converts the raw expression string into a token stream.
2. **Parser** — hand-written recursive-descent parser implementing the precedence in §2,
   producing an AST of typed nodes (literals, variable refs, unary/binary ops, ternary,
   function calls).
3. **Constant folding** — a parse-time transformation that collapses any subtree whose
   operands are all literal constants into a single literal node. Covers:
   - Arithmetic / comparison / logical ops on constants (`2 + 3` → `5`).
   - Built-in function calls with all-constant arguments (`max(2, 3)` → `3`).

   A subtree containing any variable reference is left unfolded. Folding must not change
   results; folding errors (e.g. `1/0` on constants) surface as `ParseError` at fold
   time.
4. **Cache** — maps the raw expression string → its constant-folded AST. See §5.
5. **Evaluator** — walks the cached AST against the per-call `variables` dict and returns
   a value. Stateless with respect to the cache; never mutates shared state.

## 5. Caching & thread-safety

- **What is cached:** the parsed, constant-folded AST — *not* evaluation results, since
  the same expression is evaluated against different variable sets each call.
- **Key:** the raw expression string.
- **Structure:** a plain `dict`, bounded by a configurable `maxsize` (default 1024).
  Eviction is FIFO by insertion order (Python dicts preserve insertion order, so no
  extra bookkeeping is needed). Eviction is intentionally approximate, not strict-LRU —
  see below.
- **Reads (cache hits):** performed directly against the live dict with **no lock**.
  Safe under CPython's GIL: a `dict.get` cannot observe a torn write from a concurrent
  `dict.__setitem__`.
- **Misses:** the expression is parsed and folded **outside any lock** (pure
  thread-local CPU work). A `threading.Lock` is then acquired only to (a) double-check
  whether another thread inserted the same key in the meantime, and if not (b) insert and
  evict if over capacity. The lock is held for a few dict operations only — never during
  parsing or evaluation.
- **Concurrent miss on the same new expression:** both threads parse independently
  (a rare, small redundancy), then the first to acquire the lock inserts; the second sees
  the key already present and skips its insert. Correct either way.
- **Why not strict LRU:** tracking exact recency requires mutating shared state on every
  read, which forces a lock on the hot path (cache hits) — exactly what we want to avoid
  given "millions of evaluations per second, usually for similar expressions." FIFO-ish
  eviction is a fine trade for a performance cache.

The public `evaluate()` call is therefore safe to invoke concurrently from many threads
with no external synchronization required of the caller.

## 6. Public API

A single entry point; caching is fully internal and automatic:

```python
engine = Engine(cache_maxsize=1024)  # cache_maxsize optional
result = engine.evaluate(expression: str, variables: dict) -> Any
```

Callers never see or manage the cache.

## 7. Errors

- **`ParseError`** — lexing/parsing syntax errors and constant-fold-time errors
  (e.g. constant division by zero). Raised on first parse of a given expression; cached
  reuse does not re-raise.
- **`EvaluationError`** — runtime errors: null/missing variable used in arithmetic or
  ordering comparison, division by zero with a variable operand, type mismatches
  (e.g. string + number), unknown function name, wrong function arity.

Both derive from a common base exception so callers can catch broadly or specifically.

## 8. Out of scope (write-up "with more time")

- User-registered custom functions (host app supplying its own callables).
- String functions (`upper`, `lower`, `len`, `contains`, …) and string↔number coercion.
- Strict-LRU recency (FIFO-ish approximate eviction used instead, to keep reads
  lock-free).

## 9. Testing strategy

Pytest, covering:

- **Grammar & precedence** — arithmetic, comparison, logical, ternary, unary, parens,
  strings, booleans; operator precedence and associativity.
- **Constant folding** — folded AST shape vs unfolded, equivalence of results before/after
  folding, function-call folding (`max(2,3)` → `3`), and that variable-containing subtrees
  are not folded.
- **Null semantics** — allowed paths (`== null`, ternary, `and`/`or`) vs error paths
  (null in arithmetic / ordering), with the error naming the variable.
- **Caching** — hit reuses the same AST object, miss inserts, eviction at `maxsize`.
- **Concurrency** — many threads calling `evaluate()` with a mix of new and cached
  expressions, asserting no exceptions/corruption and correct results.
- **Errors** — `ParseError` vs `EvaluationError` raised on the right inputs.

## 10. Deliverables (per assignment)

1. Working library code (Python) + tests.
2. Short write-up (≤1 page): approach, human-vs-AI decisions, what was decided on the
   vague points and why; how to use the library and what it supports.
3. AI chat transcripts.
4. Design answer (≤½ page): product proposal for the "always evaluates to 0" complaint
   (do not build it).
