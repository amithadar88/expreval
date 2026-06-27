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
    def __init__(self, tokens):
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
