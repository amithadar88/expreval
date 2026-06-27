class ExprError(Exception):
    """Base class for all expression engine errors."""


class ParseError(ExprError):
    """Raised for lexing, parsing, or constant-fold-time errors."""


class EvaluationError(ExprError):
    """Raised for runtime evaluation errors."""
