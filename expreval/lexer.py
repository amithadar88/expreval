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


def tokenize(expression: str) -> list:
    tokens = []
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
