"""Generate small, plausible faults in Python source."""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass

COMPARE_SWAPS = {
    ast.Lt: ast.LtE, ast.LtE: ast.Lt,
    ast.Gt: ast.GtE, ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq,
    ast.In: ast.NotIn, ast.NotIn: ast.In,
    ast.Is: ast.IsNot, ast.IsNot: ast.Is,
}
BINOP_SWAPS = {
    ast.Add: ast.Sub, ast.Sub: ast.Add,
    ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult,
    ast.Div: ast.Mult, ast.Mod: ast.FloorDiv,
}


@dataclass(frozen=True)
class Mutant:
    line: int
    description: str
    source: str


def _variants(node: ast.AST) -> list[tuple[str, ast.AST]]:
    """Every single-fault replacement for one node."""
    out: list[tuple[str, ast.AST]] = []
    if isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            new_op = COMPARE_SWAPS.get(type(op))
            if new_op:
                new = copy.deepcopy(node)
                new.ops[i] = new_op()
                out.append((f"{type(op).__name__} -> {new_op.__name__}", new))
    elif isinstance(node, (ast.BinOp, ast.AugAssign)):
        new_op = BINOP_SWAPS.get(type(node.op))
        if new_op:
            new = copy.deepcopy(node)
            new.op = new_op()
            out.append((f"{type(node.op).__name__} -> {new_op.__name__}", new))
    elif isinstance(node, ast.BoolOp):
        new = copy.deepcopy(node)
        new.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        out.append((f"{type(node.op).__name__} -> {type(new.op).__name__}", new))
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        out.append(("remove not", copy.deepcopy(node.operand)))
    elif isinstance(node, ast.Constant):
        # bool is a subclass of int, so it has to be tested first
        if isinstance(node.value, bool):
            out.append((f"{node.value} -> {not node.value}", ast.Constant(not node.value)))
        elif isinstance(node.value, int):
            out.append((f"{node.value} -> {node.value + 1}", ast.Constant(node.value + 1)))
    elif isinstance(node, ast.Return) and node.value is not None:
        if not (isinstance(node.value, ast.Constant) and node.value.value is None):
            out.append(("return value -> None", ast.Return(ast.Constant(None))))
    return out


class _ReplaceNth(ast.NodeTransformer):
    def __init__(self, target: int, replacement: ast.AST):
        self.target, self.replacement, self.seen = target, replacement, -1

    def visit(self, node: ast.AST) -> ast.AST:
        self.seen += 1
        if self.seen == self.target:
            return ast.copy_location(self.replacement, node)
        return self.generic_visit(node)


def _preorder(node: ast.AST):
    yield node
    for child in ast.iter_child_nodes(node):
        yield from _preorder(child)


def generate_mutants(source: str) -> list[Mutant]:
    """Return one mutant per fault, in source order. Each has exactly one change."""
    tree = ast.parse(source)
    baseline = ast.unparse(tree)
    mutants = []
    for index, node in enumerate(_preorder(tree)):
        for description, replacement in _variants(node):
            mutated = _ReplaceNth(index, replacement).visit(copy.deepcopy(tree))
            text = ast.unparse(ast.fix_missing_locations(mutated))
            if text != baseline:
                mutants.append(Mutant(node.lineno, description, text + "\n"))
    return mutants
