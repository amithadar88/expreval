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
