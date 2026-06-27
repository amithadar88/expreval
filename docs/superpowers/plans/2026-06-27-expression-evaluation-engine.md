# Expression Evaluation Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a thread-safe Python library that evaluates string expressions (arithmetic, comparison, logical, ternary, strings, booleans, null, built-in functions) against caller-supplied variables, optimized for high-scale repeated evaluation via AST caching and parse-time constant folding.

**Architecture:** A classic pipeline — Lexer → recursive-descent Parser → constant-folding pass → AST cache → tree-walking Evaluator. The public `Engine.evaluate(expr, variables)` parses-or-fetches-from-cache (lock-free reads, brief lock only on miss-insert) then walks the cached folded AST against per-call variables.

**Tech Stack:** Python 3.9+, standard library only (`threading`, `math`), pytest for tests.

## Global Constraints

- Python 3.9+ compatible. Standard library only for the engine (no third-party runtime deps). pytest allowed as a dev/test dependency.
- Package name: `expreval`. Source under `expreval/`, tests under `tests/`.
- Word operators `and` / `or` / `not` (not `&&` / `||` / `!`).
- Functions resolve through a per-`Engine` **name → callable registry**. Built-in defaults, always present: `abs`, `min`, `max`, `round`, `sqrt`, `pow`, `floor`, `ceil`. Callers may inject their own via `Engine(functions={...})` (this is how "defining functions" is supported — no in-expression `let`/`fn` grammar). A registered name **must not collide with a built-in** (Engine raises `ValueError`), so constant folding of built-in names stays sound. Only built-in defaults are foldable (assumed pure); caller-registered calls are never constant-folded.
- Null semantics: missing variable == `null`; `null` allowed in `==`/`!=`/ternary-condition/`and`/`or`; `null` (or missing var) in arithmetic or ordering comparison (`< <= > >=`) raises `EvaluationError` naming the variable.
- No implicit string↔number coercion; `+` concatenates two strings or adds two numbers, mixing raises `EvaluationError`.
- Exceptions: `ExprError` (base), `ParseError` (lex/parse/fold-time), `EvaluationError` (runtime). All importable from `expreval`.
- Public API: `Engine(cache_maxsize=1024, functions: dict | None = None)` and `engine.evaluate(expression: str, variables: dict | None = None) -> Any`. The registry is built once at construction and read-only afterward (no locking needed).
- Cache stores the constant-folded AST keyed by raw expression string; lock-free `dict.get` reads, `threading.Lock` only around miss-time double-check + insert + FIFO eviction.

---

## File Structure

- `expreval/__init__.py` — public exports: `Engine`, `ExprError`, `ParseError`, `EvaluationError`.
- `expreval/errors.py` — exception classes.
- `expreval/tokens.py` — `TokenType` enum, `Token` dataclass.
- `expreval/lexer.py` — `tokenize(expression: str) -> list[Token]`.
- `expreval/ast_nodes.py` — AST node dataclasses (`Literal`, `Var`, `UnaryOp`, `BinaryOp`, `LogicalOp`, `Not`, `Ternary`, `Call`).
- `expreval/parser.py` — `Parser` (recursive descent) → `parse(expression) -> Node`.
- `expreval/builtins.py` — `DEFAULT_FUNCTIONS` (data-driven table of validated built-ins), `make_user_function` (wraps a caller callable, re-raising its errors as `EvaluationError`), and `resolve(name, functions)`.
- `expreval/folder.py` — `fold(node) -> Node` constant-folding pass.
- `expreval/evaluator.py` — `evaluate_node(node, variables, functions=DEFAULT_FUNCTIONS) -> Any` tree-walker.
- `expreval/engine.py` — `Engine` class with cache + `evaluate`.
- `tests/` — one test file per module plus `test_engine.py` and `test_concurrency.py`.

---

## Task 1: Project scaffold, errors, tokens

**Files:**
- Create: `expreval/__init__.py`
- Create: `expreval/errors.py`
- Create: `expreval/tokens.py`
- Create: `pyproject.toml`
- Test: `tests/test_errors.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `ExprError(Exception)`, `ParseError(ExprError)`, `EvaluationError(ExprError)` in `expreval/errors.py`, re-exported from `expreval`.
  - `TokenType` (Enum) and `Token` (dataclass with `type: TokenType`, `value: Any`, `pos: int`) in `expreval/tokens.py`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_errors.py
import pytest
from expreval import ExprError, ParseError, EvaluationError


def test_exception_hierarchy():
    assert issubclass(ParseError, ExprError)
    assert issubclass(EvaluationError, ExprError)
    assert issubclass(ExprError, Exception)


def test_errors_carry_message():
    with pytest.raises(ParseError, match="boom"):
        raise ParseError("boom")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_errors.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'expreval'`.

- [ ] **Step 3: Write minimal implementation**

```toml
# pyproject.toml
[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"

[project]
name = "expreval"
version = "0.1.0"
description = "High-scale expression evaluation engine with AST caching and constant folding"
requires-python = ">=3.9"
dependencies = []

[project.optional-dependencies]
test = ["pytest>=7"]

[tool.setuptools.packages.find]
include = ["expreval*"]
```

```python
# expreval/errors.py
class ExprError(Exception):
    """Base class for all expression engine errors."""


class ParseError(ExprError):
    """Raised for lexing, parsing, or constant-fold-time errors."""


class EvaluationError(ExprError):
    """Raised for runtime evaluation errors."""
```

```python
# expreval/tokens.py
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any


class TokenType(Enum):
    NUMBER = auto()
    STRING = auto()
    BOOL = auto()
    NULL = auto()
    IDENT = auto()
    # operators / punctuation
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SLASH = auto()
    LPAREN = auto()
    RPAREN = auto()
    COMMA = auto()
    QUESTION = auto()
    COLON = auto()
    EQ = auto()       # ==
    NE = auto()       # !=
    LT = auto()
    LE = auto()
    GT = auto()
    GE = auto()
    AND = auto()      # and
    OR = auto()       # or
    NOT = auto()      # not
    EOF = auto()


@dataclass(frozen=True)
class Token:
    type: TokenType
    value: Any
    pos: int
```

```python
# expreval/__init__.py
from expreval.errors import ExprError, ParseError, EvaluationError

__all__ = ["ExprError", "ParseError", "EvaluationError"]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_errors.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml expreval/ tests/test_errors.py
git commit -m "feat: project scaffold, error hierarchy, token definitions"
```

---

## Task 2: Lexer

**Files:**
- Create: `expreval/lexer.py`
- Test: `tests/test_lexer.py`

**Interfaces:**
- Consumes: `TokenType`, `Token` from `expreval/tokens.py`; `ParseError` from `expreval/errors.py`.
- Produces: `tokenize(expression: str) -> list[Token]` (always ends with one `EOF` token). Numbers lex to `int` when no `.`/`e`, else `float`. Keywords `true`/`false` → `BOOL` (value `True`/`False`), `null` → `NULL` (value `None`), `and`/`or`/`not` → their token types. Other identifiers → `IDENT` with the name string as value.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_lexer.py
import pytest
from expreval.lexer import tokenize
from expreval.tokens import TokenType as T
from expreval.errors import ParseError


def types(expr):
    return [tok.type for tok in tokenize(expr)]


def test_arithmetic_tokens():
    assert types("2 + 3 * (x - 1)") == [
        T.NUMBER, T.PLUS, T.NUMBER, T.STAR, T.LPAREN,
        T.IDENT, T.MINUS, T.NUMBER, T.RPAREN, T.EOF,
    ]


def test_number_values_int_and_float():
    toks = tokenize("2 2.5 3e2")
    assert toks[0].value == 2 and isinstance(toks[0].value, int)
    assert toks[1].value == 2.5
    assert toks[2].value == 300.0


def test_comparison_and_logical_keywords():
    assert types("x >= 1 and y == 2 or not z") == [
        T.IDENT, T.GE, T.NUMBER, T.AND, T.IDENT, T.EQ, T.NUMBER,
        T.OR, T.NOT, T.IDENT, T.EOF,
    ]


def test_literals_bool_null_string():
    toks = tokenize('true false null "hi" \'yo\'')
    assert (toks[0].type, toks[0].value) == (T.BOOL, True)
    assert (toks[1].type, toks[1].value) == (T.BOOL, False)
    assert (toks[2].type, toks[2].value) == (T.NULL, None)
    assert (toks[3].type, toks[3].value) == (T.STRING, "hi")
    assert (toks[4].type, toks[4].value) == (T.STRING, "yo")


def test_ternary_punctuation():
    assert types("a ? b : c") == [
        T.IDENT, T.QUESTION, T.IDENT, T.COLON, T.IDENT, T.EOF,
    ]


def test_unterminated_string_raises():
    with pytest.raises(ParseError, match="Unterminated string"):
        tokenize('"oops')


def test_unexpected_char_raises():
    with pytest.raises(ParseError, match="Unexpected character"):
        tokenize("2 @ 3")


@pytest.mark.parametrize("bad", ["2.3.4", "3e", "1e+"])
def test_malformed_number_raises_parse_error(bad):
    # greedy number scan + float()/int() must surface as ParseError, not ValueError
    with pytest.raises(ParseError, match="Invalid number"):
        tokenize(bad)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_lexer.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'expreval.lexer'`.

- [ ] **Step 3: Write minimal implementation**

```python
# expreval/lexer.py
from expreval.errors import ParseError
from expreval.tokens import Token, TokenType as T

_KEYWORDS = {
    "true": (T.BOOL, True),
    "false": (T.BOOL, False),
    "null": (T.NULL, None),
    "and": (T.AND, "and"),
    "or": (T.OR, "or"),
    "not": (T.NOT, "not"),
}

# Two-char operators checked before single-char.
_TWO_CHAR = {
    "==": T.EQ,
    "!=": T.NE,
    "<=": T.LE,
    ">=": T.GE,
}

_ONE_CHAR = {
    "+": T.PLUS, "-": T.MINUS, "*": T.STAR, "/": T.SLASH,
    "(": T.LPAREN, ")": T.RPAREN, ",": T.COMMA,
    "?": T.QUESTION, ":": T.COLON, "<": T.LT, ">": T.GT,
}


def tokenize(expression: str) -> list[Token]:
    tokens: list[Token] = []
    i, n = 0, len(expression)
    while i < n:
        c = expression[i]
        if c.isspace():
            i += 1
            continue
        if c.isdigit() or (c == "." and i + 1 < n and expression[i + 1].isdigit()):
            j = i
            is_float = False
            while j < n and (expression[j].isdigit() or expression[j] in ".eE"
                             or (expression[j] in "+-" and j > i and expression[j - 1] in "eE")):
                if expression[j] in ".eE":
                    is_float = True
                j += 1
            text = expression[i:j]
            try:
                value = float(text) if is_float else int(text)
            except ValueError:
                raise ParseError(f"Invalid number {text!r} at position {i}")
            tokens.append(Token(T.NUMBER, value, i))
            i = j
            continue
        if c in "\"'":
            quote = c
            j = i + 1
            buf = []
            while j < n and expression[j] != quote:
                buf.append(expression[j])
                j += 1
            if j >= n:
                raise ParseError(f"Unterminated string at position {i}")
            tokens.append(Token(T.STRING, "".join(buf), i))
            i = j + 1
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (expression[j].isalnum() or expression[j] == "_"):
                j += 1
            word = expression[i:j]
            if word in _KEYWORDS:
                ttype, val = _KEYWORDS[word]
                tokens.append(Token(ttype, val, i))
            else:
                tokens.append(Token(T.IDENT, word, i))
            i = j
            continue
        two = expression[i:i + 2]
        if two in _TWO_CHAR:
            tokens.append(Token(_TWO_CHAR[two], two, i))
            i += 2
            continue
        if c in _ONE_CHAR:
            tokens.append(Token(_ONE_CHAR[c], c, i))
            i += 1
            continue
        raise ParseError(f"Unexpected character {c!r} at position {i}")
    tokens.append(Token(T.EOF, None, n))
    return tokens
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_lexer.py -v`
Expected: PASS (10 passed — the 3 malformed-number cases are parametrized).

- [ ] **Step 5: Commit**

```bash
git add expreval/lexer.py tests/test_lexer.py
git commit -m "feat: lexer for arithmetic, comparison, logical, literals, ternary"
```

---

## Task 3: AST nodes

**Files:**
- Create: `expreval/ast_nodes.py`
- Test: `tests/test_ast_nodes.py`

**Interfaces:**
- Consumes: nothing.
- Produces frozen dataclasses in `expreval/ast_nodes.py`:
  - `Literal(value: Any)`
  - `Var(name: str)`
  - `UnaryOp(op: str, operand: Node)` — `op` is `"-"`.
  - `BinaryOp(op: str, left: Node, right: Node)` — `op` in `{"+","-","*","/","==","!=","<","<=",">",">="}`.
  - `LogicalOp(op: str, left: Node, right: Node)` — `op` in `{"and","or"}`.
  - `Not(operand: Node)`
  - `Ternary(cond: Node, then: Node, otherwise: Node)`
  - `Call(name: str, args: tuple[Node, ...])` — a `tuple` (not a list) so nodes stay frozen/hashable.
  - `Node` is a `Union` type alias of the above.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ast_nodes.py
from expreval.ast_nodes import (
    Literal, Var, UnaryOp, BinaryOp, LogicalOp, Not, Ternary, Call,
)


def test_nodes_construct_and_are_equal_by_value():
    assert Literal(5) == Literal(5)
    assert BinaryOp("+", Literal(2), Literal(3)) == BinaryOp("+", Literal(2), Literal(3))
    assert Var("x") != Var("y")


def test_nested_structure_holds():
    node = Ternary(
        cond=BinaryOp(">", Var("x"), Literal(0)),
        then=Literal("pos"),
        otherwise=Call("abs", (Var("x"),)),  # args is a tuple, not a list
    )
    assert node.cond.op == ">"
    assert node.otherwise.name == "abs"
    assert isinstance(node.then, Literal)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_ast_nodes.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'expreval.ast_nodes'`.

- [ ] **Step 3: Write minimal implementation**

```python
# expreval/ast_nodes.py
from dataclasses import dataclass
from typing import Any, Union


@dataclass(frozen=True)
class Literal:
    value: Any


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class UnaryOp:
    op: str
    operand: "Node"


@dataclass(frozen=True)
class BinaryOp:
    op: str
    left: "Node"
    right: "Node"


@dataclass(frozen=True)
class LogicalOp:
    op: str
    left: "Node"
    right: "Node"


@dataclass(frozen=True)
class Not:
    operand: "Node"


@dataclass(frozen=True)
class Ternary:
    cond: "Node"
    then: "Node"
    otherwise: "Node"


@dataclass(frozen=True)
class Call:
    name: str
    args: tuple  # tuple of Node, frozen for hashability


Node = Union[Literal, Var, UnaryOp, BinaryOp, LogicalOp, Not, Ternary, Call]
```

Note: `Call.args` is a `tuple` (not `list`) so nodes stay hashable/frozen. The parser must pass a tuple, and tests must construct `Call` with a tuple (the Step 1 test already does).

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_ast_nodes.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add expreval/ast_nodes.py tests/test_ast_nodes.py
git commit -m "feat: AST node dataclasses"
```

---

## Task 4: Parser

**Files:**
- Create: `expreval/parser.py`
- Test: `tests/test_parser.py`

**Interfaces:**
- Consumes: `tokenize` from `expreval/lexer.py`; `Token`, `TokenType` from `expreval/tokens.py`; all AST nodes from `expreval/ast_nodes.py`; `ParseError`.
- Produces: `parse(expression: str) -> Node`. Precedence (low→high): ternary `?:` → `or` → `and` → `not` → equality `== !=` → comparison `< <= > >=` → additive `+ -` → multiplicative `* /` → unary `-` → primary (literal, var, `(expr)`, `name(args)`). Function call args are parsed into a `tuple`. Trailing tokens after a complete expression raise `ParseError`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_parser.py
import pytest
from expreval.parser import parse
from expreval.ast_nodes import (
    Literal, Var, UnaryOp, BinaryOp, LogicalOp, Not, Ternary, Call,
)
from expreval.errors import ParseError


def test_precedence_mul_over_add():
    # 2 + 3 * 4  ->  2 + (3 * 4)
    assert parse("2 + 3 * 4") == BinaryOp(
        "+", Literal(2), BinaryOp("*", Literal(3), Literal(4))
    )


def test_parentheses_override_precedence():
    assert parse("(2 + 3) * 4") == BinaryOp(
        "*", BinaryOp("+", Literal(2), Literal(3)), Literal(4)
    )


def test_left_associative_subtraction():
    # 10 - 3 - 2 -> (10 - 3) - 2
    assert parse("10 - 3 - 2") == BinaryOp(
        "-", BinaryOp("-", Literal(10), Literal(3)), Literal(2)
    )


def test_unary_minus():
    assert parse("-x") == UnaryOp("-", Var("x"))


def test_logical_and_or_precedence():
    # a or b and c -> a or (b and c)
    assert parse("a or b and c") == LogicalOp(
        "or", Var("a"), LogicalOp("and", Var("b"), Var("c"))
    )


def test_not_binds_tighter_than_and():
    # not a and b -> (not a) and b
    assert parse("not a and b") == LogicalOp("and", Not(Var("a")), Var("b"))


def test_comparison_and_equality():
    assert parse("x < 1 == false") == BinaryOp(
        "==", BinaryOp("<", Var("x"), Literal(1)), Literal(False)
    )


def test_ternary_right_associative():
    # a ? b : c ? d : e -> a ? b : (c ? d : e)
    assert parse("a ? b : c ? d : e") == Ternary(
        Var("a"), Var("b"), Ternary(Var("c"), Var("d"), Var("e"))
    )


def test_function_call_with_args():
    assert parse("max(a, 2)") == Call("max", (Var("a"), Literal(2)))


def test_call_no_args():
    assert parse("foo()") == Call("foo", ())


def test_string_literal():
    assert parse('"hi"') == Literal("hi")


def test_trailing_tokens_raise():
    with pytest.raises(ParseError, match="Unexpected"):
        parse("2 3")


def test_missing_rparen_raises():
    with pytest.raises(ParseError, match="Expected"):
        parse("(2 + 3")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_parser.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'expreval.parser'`.

- [ ] **Step 3: Write minimal implementation**

```python
# expreval/parser.py
from expreval.errors import ParseError
from expreval.lexer import tokenize
from expreval.tokens import Token, TokenType as T
from expreval.ast_nodes import (
    Literal, Var, UnaryOp, BinaryOp, LogicalOp, Not, Ternary, Call, Node,
)

_EQUALITY = {T.EQ: "==", T.NE: "!="}
_COMPARISON = {T.LT: "<", T.LE: "<=", T.GT: ">", T.GE: ">="}
_ADDITIVE = {T.PLUS: "+", T.MINUS: "-"}
_MULTIPLICATIVE = {T.STAR: "*", T.SLASH: "/"}


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.i = 0

    @property
    def cur(self) -> Token:
        return self.tokens[self.i]

    def advance(self) -> Token:
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def expect(self, ttype: T) -> Token:
        if self.cur.type != ttype:
            raise ParseError(
                f"Expected {ttype.name} but found {self.cur.type.name} "
                f"at position {self.cur.pos}"
            )
        return self.advance()

    def parse(self) -> Node:
        node = self.ternary()
        if self.cur.type != T.EOF:
            raise ParseError(
                f"Unexpected {self.cur.type.name} at position {self.cur.pos}"
            )
        return node

    def ternary(self) -> Node:
        cond = self.logic_or()
        if self.cur.type == T.QUESTION:
            self.advance()
            then = self.ternary()
            self.expect(T.COLON)
            otherwise = self.ternary()
            return Ternary(cond, then, otherwise)
        return cond

    def logic_or(self) -> Node:
        node = self.logic_and()
        while self.cur.type == T.OR:
            self.advance()
            node = LogicalOp("or", node, self.logic_and())
        return node

    def logic_and(self) -> Node:
        node = self.logic_not()
        while self.cur.type == T.AND:
            self.advance()
            node = LogicalOp("and", node, self.logic_not())
        return node

    def logic_not(self) -> Node:
        if self.cur.type == T.NOT:
            self.advance()
            return Not(self.logic_not())
        return self.equality()

    def equality(self) -> Node:
        node = self.comparison()
        while self.cur.type in _EQUALITY:
            op = _EQUALITY[self.advance().type]
            node = BinaryOp(op, node, self.comparison())
        return node

    def comparison(self) -> Node:
        node = self.additive()
        while self.cur.type in _COMPARISON:
            op = _COMPARISON[self.advance().type]
            node = BinaryOp(op, node, self.additive())
        return node

    def additive(self) -> Node:
        node = self.multiplicative()
        while self.cur.type in _ADDITIVE:
            op = _ADDITIVE[self.advance().type]
            node = BinaryOp(op, node, self.multiplicative())
        return node

    def multiplicative(self) -> Node:
        node = self.unary()
        while self.cur.type in _MULTIPLICATIVE:
            op = _MULTIPLICATIVE[self.advance().type]
            node = BinaryOp(op, node, self.unary())
        return node

    def unary(self) -> Node:
        if self.cur.type == T.MINUS:
            self.advance()
            return UnaryOp("-", self.unary())
        return self.primary()

    def primary(self) -> Node:
        tok = self.cur
        if tok.type in (T.NUMBER, T.STRING, T.BOOL, T.NULL):
            self.advance()
            return Literal(tok.value)
        if tok.type == T.LPAREN:
            self.advance()
            node = self.ternary()
            self.expect(T.RPAREN)
            return node
        if tok.type == T.IDENT:
            self.advance()
            if self.cur.type == T.LPAREN:
                self.advance()
                args = []
                if self.cur.type != T.RPAREN:
                    args.append(self.ternary())
                    while self.cur.type == T.COMMA:
                        self.advance()
                        args.append(self.ternary())
                self.expect(T.RPAREN)
                return Call(tok.value, tuple(args))
            return Var(tok.value)
        raise ParseError(
            f"Unexpected {tok.type.name} at position {tok.pos}"
        )


def parse(expression: str) -> Node:
    return Parser(tokenize(expression)).parse()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_parser.py -v`
Expected: PASS (13 passed).

- [ ] **Step 5: Commit**

```bash
git add expreval/parser.py tests/test_parser.py
git commit -m "feat: recursive-descent parser with full precedence"
```

---

## Task 5: Built-in functions

**Files:**
- Create: `expreval/builtins.py`
- Test: `tests/test_builtins.py`

**Interfaces:**
- Consumes: `EvaluationError`.
- Produces (all entries share one shape: `callable(args: list) -> Any`):
  - `DEFAULT_FUNCTIONS: dict[str, callable]` — built-ins, built **once at import** from a data-driven `_SPECS` table of `(callable, min_arity, max_arity)`. A single `_validated` factory enforces arity + numeric/non-null args (no per-function boilerplate, no per-call closure allocation). Names/arities: `abs`/`sqrt`/`floor`/`ceil`=(1,1), `pow`=(2,2), `round`=(1,2), `min`/`max`=(2,None).
  - `make_user_function(name, fn) -> callable` — wraps a caller-supplied `fn(*args)`, re-raising any non-`EvaluationError` exception it throws as `EvaluationError(name: ...)`. No arity/type pre-checks (the engine can't know a user function's signature).
  - `resolve(name, functions) -> callable` — looks `name` up in the supplied registry, raising `EvaluationError("Unknown function ...")` on miss. Single resolution path shared by the evaluator and tests.
  - `call_builtin(name, args)` — thin test convenience: `resolve(name, DEFAULT_FUNCTIONS)(args)`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_builtins.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_builtins.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'expreval.builtins'`.

- [ ] **Step 3: Write minimal implementation**

```python
# expreval/builtins.py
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_builtins.py -v`
Expected: PASS (8 passed).

- [ ] **Step 5: Commit**

```bash
git add expreval/builtins.py tests/test_builtins.py
git commit -m "feat: built-in math functions with arity and type checks"
```

---

## Task 6: Evaluator

**Files:**
- Create: `expreval/evaluator.py`
- Test: `tests/test_evaluator.py`

**Interfaces:**
- Consumes: all AST nodes; `DEFAULT_FUNCTIONS`, `resolve` from `expreval/builtins.py`; `EvaluationError`.
- Produces: `evaluate_node(node: Node, variables: dict, functions: dict = DEFAULT_FUNCTIONS) -> Any`. `functions` defaults to the built-ins so the folder and unit tests can call it with two args; the `Engine` passes its merged per-instance registry. `functions` is threaded through **every** recursive call. Semantics:
  - `Literal` → its value. `Var` → `variables.get(name)` (missing → `None`).
  - Arithmetic `+ - * /`: operands must be non-null numbers (or two strings for `+`); null/missing operand raises `EvaluationError` naming the variable if known; `/` by zero raises `EvaluationError`. No bool-as-number (treat `bool` operands to arithmetic as error to avoid `True+1==2` surprises).
  - Ordering `< <= > >=`: null operand raises `EvaluationError`; otherwise Python comparison (numbers, or strings).
  - Equality `== !=`: total — any operands including null compare without error.
  - `and`/`or`: short-circuit, Python truthiness; `not`: logical negation.
  - `Ternary`: eval `cond` for truthiness, then one branch.
  - `Call`: eval args then `resolve(name, functions)(args)` — unknown name → `EvaluationError`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_evaluator.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_evaluator.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'expreval.evaluator'`.

- [ ] **Step 3: Write minimal implementation**

```python
# expreval/evaluator.py
from expreval.ast_nodes import (
    Literal, Var, UnaryOp, BinaryOp, LogicalOp, Not, Ternary, Call,
)
from expreval.builtins import DEFAULT_FUNCTIONS, resolve
from expreval.errors import EvaluationError

_ORDER = {
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _describe(node):
    # Used to name the offending operand in null errors.
    return f"variable {node.name!r}" if isinstance(node, Var) else "value"


def _require_non_null(value, node):
    if value is None:
        raise EvaluationError(f"{_describe(node)} is null/undefined")
    return value


def evaluate_node(node, variables, functions=DEFAULT_FUNCTIONS):
    t = type(node)

    if t is Literal:
        return node.value

    if t is Var:
        return variables.get(node.name)

    if t is UnaryOp:  # only "-"
        val = evaluate_node(node.operand, variables, functions)
        _require_non_null(val, node.operand)
        if not _is_number(val):
            raise EvaluationError(f"unary '-' requires a number, got {val!r}")
        return -val

    if t is Not:
        return not evaluate_node(node.operand, variables, functions)

    if t is LogicalOp:
        left = evaluate_node(node.left, variables, functions)
        if node.op == "and":
            return evaluate_node(node.right, variables, functions) if left else left
        else:  # or
            return left if left else evaluate_node(node.right, variables, functions)

    if t is Ternary:
        cond = evaluate_node(node.cond, variables, functions)
        return (evaluate_node(node.then, variables, functions) if cond
                else evaluate_node(node.otherwise, variables, functions))

    if t is Call:
        args = [evaluate_node(a, variables, functions) for a in node.args]
        return resolve(node.name, functions)(args)

    if t is BinaryOp:
        op = node.op
        left = evaluate_node(node.left, variables, functions)
        right = evaluate_node(node.right, variables, functions)

        if op == "==":
            return left == right
        if op == "!=":
            return left != right

        if op in _ORDER:
            _require_non_null(left, node.left)
            _require_non_null(right, node.right)
            return _ORDER[op](left, right)

        # arithmetic
        _require_non_null(left, node.left)
        _require_non_null(right, node.right)
        if op == "+":
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if _is_number(left) and _is_number(right):
                return left + right
            raise EvaluationError(
                f"'+' requires two numbers or two strings, got "
                f"{type(left).__name__} and {type(right).__name__}"
            )
        # -, *, / require numbers
        if not (_is_number(left) and _is_number(right)):
            raise EvaluationError(
                f"'{op}' requires numbers, got "
                f"{type(left).__name__} and {type(right).__name__}"
            )
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "/":
            if right == 0:
                raise EvaluationError("division by zero")
            return left / right

    raise EvaluationError(f"Cannot evaluate node {node!r}")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_evaluator.py -v`
Expected: PASS (12 passed).

- [ ] **Step 5: Commit**

```bash
git add expreval/evaluator.py tests/test_evaluator.py
git commit -m "feat: tree-walking evaluator with null and type semantics"
```

---

## Task 7: Constant folder

**Files:**
- Create: `expreval/folder.py`
- Test: `tests/test_folder.py`

**Interfaces:**
- Consumes: all AST nodes; `evaluate_node`, `DEFAULT_FUNCTIONS` from `expreval`'s evaluator/builtins; `EvaluationError`, `ParseError`.
- Produces: `fold(node: Node) -> Node`. Bottom-up: recursively fold children; if a node (after folding children) contains only `Literal` descendants in the positions that matter, evaluate that subtree with empty variables and replace it with `Literal(result)`. A subtree containing any `Var` is not folded. `and`/`or`/`Ternary` may partially fold (fold children even when not collapsible). If evaluating a constant subtree raises `EvaluationError` (e.g. `1/0`, `"a"+1`), re-raise as `ParseError` (the error is statically determinable). A `Call` is folded **only if** all args are `Literal` **and** the name is in `DEFAULT_FUNCTIONS` (a built-in, assumed pure): `max(2,3)` → `Literal(3)`. A call to a caller-registered name (or one with a `Var` arg) is left as a `Call` and runs every evaluation — the folder has no access to the per-engine registry by design, which also guarantees user functions are never folded.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_folder.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_folder.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'expreval.folder'`.

- [ ] **Step 3: Write minimal implementation**

```python
# expreval/folder.py
from expreval.ast_nodes import (
    Literal, Var, UnaryOp, BinaryOp, LogicalOp, Not, Ternary, Call,
)
from expreval.evaluator import evaluate_node
from expreval.builtins import DEFAULT_FUNCTIONS
from expreval.errors import EvaluationError, ParseError

_EMPTY: dict = {}


def _as_literal(node):
    """Evaluate a fully-constant node to a Literal, turning runtime errors
    into ParseErrors since they are statically determinable."""
    try:
        return Literal(evaluate_node(node, _EMPTY))
    except EvaluationError as e:
        raise ParseError(str(e)) from e


def fold(node):
    t = type(node)

    if t is Literal:
        return node
    if t is Var:
        return node

    if t is UnaryOp:
        operand = fold(node.operand)
        rebuilt = UnaryOp(node.op, operand)
        if isinstance(operand, Literal):
            return _as_literal(rebuilt)
        return rebuilt

    if t is Not:
        operand = fold(node.operand)
        rebuilt = Not(operand)
        if isinstance(operand, Literal):
            return _as_literal(rebuilt)
        return rebuilt

    if t in (BinaryOp, LogicalOp):
        left = fold(node.left)
        right = fold(node.right)
        rebuilt = t(node.op, left, right)
        if isinstance(left, Literal) and isinstance(right, Literal):
            return _as_literal(rebuilt)
        return rebuilt

    if t is Ternary:
        cond = fold(node.cond)
        then = fold(node.then)
        otherwise = fold(node.otherwise)
        if isinstance(cond, Literal):
            # cond is constant: collapse to the chosen branch (already folded)
            return then if cond.value else otherwise
        return Ternary(cond, then, otherwise)

    if t is Call:
        args = tuple(fold(a) for a in node.args)
        rebuilt = Call(node.name, args)
        # Only built-ins are assumed pure and therefore foldable.
        if node.name in DEFAULT_FUNCTIONS and all(isinstance(a, Literal) for a in args):
            return _as_literal(rebuilt)
        return rebuilt

    raise ParseError(f"Cannot fold node {node!r}")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_folder.py -v`
Expected: PASS (10 passed).

- [ ] **Step 5: Commit**

```bash
git add expreval/folder.py tests/test_folder.py
git commit -m "feat: constant-folding pass over the AST"
```

---

## Task 8: Engine (cache + public API)

**Files:**
- Create: `expreval/engine.py`
- Modify: `expreval/__init__.py` (export `Engine`)
- Test: `tests/test_engine.py`

**Interfaces:**
- Consumes: `parse` from `expreval/parser.py`; `fold` from `expreval/folder.py`; `evaluate_node` from `expreval/evaluator.py`; `DEFAULT_FUNCTIONS`, `make_user_function` from `expreval/builtins.py`; `threading`.
- Produces: `Engine(cache_maxsize: int = 1024, functions: dict | None = None)` with `evaluate(expression: str, variables: dict | None = None) -> Any`. Internals: `self._cache: dict[str, Node]`, `self._lock = threading.Lock()`, `self._functions` = `DEFAULT_FUNCTIONS` plus wrapped caller functions (raising `ValueError` if a caller name collides with a built-in). `evaluate` does a lock-free `self._cache.get(expression)`; on miss, parse+fold outside the lock, then under the lock double-check and insert, evicting the oldest (first) key if over `cache_maxsize`; finally `evaluate_node(tree, variables, self._functions)`. Also expose `cache_size` property and `clear_cache()` for tests/ops.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_engine.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_engine.py -v`
Expected: FAIL with `ImportError: cannot import name 'Engine'`.

- [ ] **Step 3: Write minimal implementation**

```python
# expreval/engine.py
import threading
from typing import Any, Optional

from expreval.parser import parse
from expreval.folder import fold
from expreval.evaluator import evaluate_node
from expreval.builtins import DEFAULT_FUNCTIONS, make_user_function


class Engine:
    def __init__(self, cache_maxsize: int = 1024, functions: Optional[dict] = None):
        if cache_maxsize < 1:
            raise ValueError("cache_maxsize must be >= 1")
        self._cache: dict = {}
        self._lock = threading.Lock()
        self._maxsize = cache_maxsize
        # Built-ins + caller functions; collisions with built-ins are rejected so
        # constant folding of built-in names stays sound.
        self._functions = dict(DEFAULT_FUNCTIONS)
        for name, fn in (functions or {}).items():
            if name in DEFAULT_FUNCTIONS:
                raise ValueError(f"cannot override built-in function {name!r}")
            self._functions[name] = make_user_function(name, fn)

    def evaluate(self, expression: str, variables: Optional[dict] = None) -> Any:
        if variables is None:
            variables = {}
        tree = self._cache.get(expression)        # lock-free read (cache hit)
        if tree is None:
            tree = fold(parse(expression))         # parse+fold outside the lock
            with self._lock:
                existing = self._cache.get(expression)
                if existing is not None:
                    tree = existing                # another thread won; reuse
                else:
                    self._cache[expression] = tree
                    if len(self._cache) > self._maxsize:
                        # evict oldest by insertion order (FIFO)
                        oldest = next(iter(self._cache))
                        del self._cache[oldest]
        return evaluate_node(tree, variables, self._functions)

    @property
    def cache_size(self) -> int:
        return len(self._cache)

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()
```

```python
# expreval/__init__.py
from expreval.errors import ExprError, ParseError, EvaluationError
from expreval.engine import Engine

__all__ = ["Engine", "ExprError", "ParseError", "EvaluationError"]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_engine.py -v`
Expected: PASS (12 passed).

- [ ] **Step 5: Commit**

```bash
git add expreval/engine.py expreval/__init__.py tests/test_engine.py
git commit -m "feat: Engine with AST cache and public evaluate API"
```

---

## Task 9: Concurrency test + full-suite green

**Files:**
- Create: `tests/test_concurrency.py`

**Interfaces:**
- Consumes: `Engine`.
- Produces: a stress test proving `evaluate()` is safe under many threads with mixed new+cached expressions, plus correctness of results.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_concurrency.py
import threading
from expreval import Engine


def test_concurrent_evaluation_is_correct_and_safe():
    e = Engine(cache_maxsize=64)
    errors = []
    results = []

    # Each thread evaluates a mix of shared and unique expressions.
    def worker(tid):
        try:
            for i in range(200):
                # shared expression (heavy cache contention)
                r1 = e.evaluate("a + b * 2", {"a": tid, "b": i})
                assert r1 == tid + i * 2
                # thread-unique expression (forces inserts/evictions)
                expr = f"{tid} * 100 + {i}"
                r2 = e.evaluate(expr, {})
                assert r2 == tid * 100 + i
                results.append((r1, r2))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"thread errors: {errors[:3]}"
    assert len(results) == 16 * 200
    # cache never exceeds its bound under concurrent inserts
    assert e.cache_size <= 64
```

- [ ] **Step 2: Run test to verify it fails (or passes immediately)**

Run: `python -m pytest tests/test_concurrency.py -v`
Expected: PASS if Engine is correct. If it fails/flakes, that indicates a real concurrency bug to fix in `engine.py` (do not weaken the test). The cache-bound assertion (`<= 64`) verifies eviction holds under concurrency.

- [ ] **Step 3: Run the entire suite**

Run: `python -m pytest -v`
Expected: ALL tests pass across every module.

- [ ] **Step 4: Quick manual smoke check**

Run:
```bash
python -c "from expreval import Engine; e=Engine(functions={'double': lambda x: x*2}); print(e.evaluate(\"x > 0 ? 'pos' : 'neg'\", {'x': 5})); print(e.evaluate('max(2,3) + sqrt(16)')); print(e.evaluate('double(a) + 1', {'a': 20}))"
```
Expected output:
```
pos
7.0
41
```

- [ ] **Step 5: Commit**

```bash
git add tests/test_concurrency.py
git commit -m "test: concurrency stress test for thread-safe caching"
```

---

## Task 10: README + assignment write-ups

**Files:**
- Create: `README.md`
- Create: `WRITEUP.md` (approach / human-vs-AI decisions / library description — the ≤1 page item)
- Create: `DESIGN_ANSWER.md` (the "always evaluates to 0" product proposal — ≤½ page)

**Interfaces:**
- Consumes: the finished library.
- Produces: documentation deliverables required by the assignment. No code/tests.

- [ ] **Step 1: Write `README.md`**

Cover: install (`pip install -e .`), quickstart with `Engine().evaluate(...)`, supported operators/precedence table, literals, built-in functions list, **registering caller functions** (`Engine(functions={...})`, with the no-override-of-built-ins rule), null semantics, **logical-operator return-value semantics** (`and`/`or` return an operand, not a coerced bool), thread-safety note (and the GIL caveat — correctness, not parallel speedup), caching/constant-folding explanation (only built-ins are folded), error types. Use real runnable examples that match the implemented behavior.

- [ ] **Step 2: Write `WRITEUP.md` (≤1 page)**

Sections:
- **Approach** — pipeline (lexer → parser → folder → cache → evaluator), why recursive descent, why cache the folded AST.
- **Human vs AI decisions** — human: language (Python), null-error-vs-silent-0 semantics, lock-free-read caching design (and the explicit GIL assumption — thread-safety = correctness, not parallel throughput; real scale is multi-process), the **function registry** as the reading of "define functions" (vs. in-expression `let`/`fn` lambdas, deliberately deferred), forbidding built-in overrides to keep folding sound, FIFO-approximate eviction. AI: boilerplate, test scaffolding, parser precedence implementation.
- **Vague points decided** — null/undefined handling (missing == null, error on use in math/ordering); string scope (literals + concat + equality); "define and use variables inside expressions" = caller-supplied dict (each expression *is* a computed-variable definition); "define and use functions inside expressions" = caller-registered function registry, not in-expression lambda syntax (the literal `let`/`fn` reading is noted as "with more time", with its scope-chain/grammar cost); `and`/`or` return operands (Python truthiness).
- **Library description** — how to use it, what it supports.

- [ ] **Step 3: Write `DESIGN_ANSWER.md` (≤½ page)**

Product proposal for the "my expression always evaluates to 0" complaint. Propose (do not build) an **explain/trace/debug mode**: an opt-in `evaluate(..., explain=True)` (or a separate `trace()` API) that returns, alongside the result, a structured breakdown — which variables were resolved vs treated as null/missing, the value of each subexpression, and a warning surface for silent coercions/short-circuits. Tie it back to the engine's design: because we already chose to *error loudly* on null-in-arithmetic, the "silent 0" class of bug is mostly prevented; the trace feature covers the remaining "logic surprised me" cases (e.g. unexpected truthiness, an `or` fallback firing, integer vs float). Note metrics/telemetry on most-common silent-null variables as a fast-follow.

- [ ] **Step 4: Verify examples in README actually run**

Run each runnable snippet from the README via `python -c "..."` and confirm output matches what the README claims. Fix any mismatch in the README (not the code, unless a real bug is found).

- [ ] **Step 5: Commit**

```bash
git add README.md WRITEUP.md DESIGN_ANSWER.md
git commit -m "docs: README, approach write-up, and design-answer proposal"
```

---

## Self-Review (completed during planning)

- **Spec coverage:** arithmetic/parens/var lookup (T4,T6) ✓; common math ops (T5) ✓; booleans + ternary + and/or/not (T4,T6) ✓; strings (T4,T6) ✓; define/use variables (T6 — variables supplied per-call; expression-level `let` deferred) ✓; define/use functions (T5 built-ins + T8 caller registry; in-expression `fn`/`let` lambdas deferred) ✓; thread-safe (T8,T9) ✓; null/undefined throughout (T6) ✓; parse-once cache (T8) ✓; constant folding (T7, built-ins only) ✓; write-ups + design answer (T10) ✓.
- **Placeholder scan:** no TBD/TODO; all code blocks complete.
- **Type consistency:** `Call.args` is a `tuple` everywhere (T3 nodes, T4 parser, T7 folder); `evaluate_node(node, variables, functions=DEFAULT_FUNCTIONS)` (T6) is threaded through the folder (two-arg call uses the default, T7) and the Engine (passes its merged registry, T8); `fold(node)`, `parse(expression)`, `resolve(name, functions)`/`call_builtin(name, args)` signatures consistent across consuming tasks.
- **Registry soundness:** only `DEFAULT_FUNCTIONS` are folded (T7); the Engine forbids caller names that collide with built-ins (T8), so a folded built-in call can never disagree with the live registry. User functions are wrapped so their exceptions surface as `EvaluationError`.
- **Note on "define variables/functions inside expressions":** satisfied by caller-supplied variables and a caller-injected function registry respectively. In-expression `let`/`fn` syntax (the most literal reading) was considered and deferred — it requires a lexical-scope environment chain and grammar/`Call` changes, against the 3h/KISS budget. Called out in WRITEUP and spec §8.
