# Design answer — "My expression always evaluates to 0 and it makes no sense"

**Proposal (do not build now): an opt-in explain / trace mode.**

When a user reports a result that "makes no sense," the missing information is
*why* the engine produced it — which inputs were real, which were treated as
null, and what each subexpression evaluated to. Today they only see the final
value, so they guess.

Add an opt-in trace that returns the result **plus** a structured breakdown,
without changing the fast default path:

```python
result, trace = engine.evaluate("base * rate + bonus", vars, explain=True)
# or a separate engine.trace(expr, vars) -> Trace
```

The trace would surface, per evaluation:

- **Variable resolution** — which names were found in `variables` vs treated as
  null/missing (the #1 cause of surprising results).
- **Subexpression values** — the value at each AST node, so the user sees exactly
  where the number they didn't expect entered.
- **Logic warnings** — where an `and`/`or` short-circuited and which operand it
  returned, ternary branch taken, and int-vs-float surprises (`1/2 == 0.5`).

**Why this fits the engine's existing design.** We already chose to *error loudly*
on null-in-arithmetic and null-in-ordering, so the literal "always 0" failure
mode (silent coercion of a missing variable to `0`) is largely **prevented at the
source** — that caller would get a named `EvaluationError`, not a silent `0`. The
trace mode covers the remaining "the logic surprised me" cases: an unexpected
`or` fallback firing, a value that's truthy/falsy in a way the author didn't
intend, or a ternary taking the other branch.

**Fast-follow:** emit lightweight telemetry on the most common
null/missing-variable names across production evaluations, so the platform team
can proactively spot expressions that frequently reference undefined inputs —
turning individual complaints into a fixable signal.
