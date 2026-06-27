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
