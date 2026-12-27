import ast

from verifier_audit import generate_mutants


def descriptions(source):
    return [m.description for m in generate_mutants(source)]


def test_each_mutant_is_valid_and_different():
    source = "def f(a, b):\n    if a < b and not b:\n        return a + 1\n    return True\n"
    mutants = generate_mutants(source)
    baseline = ast.unparse(ast.parse(source))
    assert len({m.source for m in mutants}) == len(mutants)
    for m in mutants:
        ast.parse(m.source)
        assert m.source.strip() != baseline


def test_covers_the_expected_fault_types():
    found = descriptions("def f(a, b):\n    if a < b and not b:\n        return a + 1\n    return True\n")
    for expected in ("Lt -> LtE", "And -> Or", "remove not", "Add -> Sub", "1 -> 2",
                     "True -> False", "return value -> None"):
        assert expected in found


def test_reports_the_source_line():
    (m,) = generate_mutants("x = 0\n\n\ny = x < z\n")[1:]
    assert m.line == 4


def test_plain_none_return_is_not_mutated():
    assert descriptions("def f():\n    return None\n") == []
