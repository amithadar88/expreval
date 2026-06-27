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
