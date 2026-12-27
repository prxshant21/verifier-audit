import pytest

from verifier_audit import audit_task
from verifier_audit.cli import main

SOLUTION = "def clamp(x, low, high):\n    if x < low:\n        return low\n    if x > high:\n        return high\n    return x\n"
BROKEN = "def clamp(x, low, high):\n    return x\n"
STRONG = """
from clamp import clamp
def test_low(): assert clamp(-5, 0, 10) == 0
def test_high(): assert clamp(50, 0, 10) == 10
def test_inside(): assert clamp(5, 0, 10) == 5
"""
WEAK = "from clamp import clamp\ndef test_low(): assert clamp(-5, 0, 10) == 0\n"


def make_task(root, tests, start=BROKEN, extra=""):
    for folder, name, text in (("start", "clamp.py", start), ("solution", "clamp.py", SOLUTION),
                               ("tests", "test_clamp.py", tests)):
        (root / folder).mkdir()
        (root / folder / name).write_text(text)
    (root / "task.toml").write_text('name = "clamp"\ntimeout_seconds = 20\n' + extra)
    return root


def test_strong_verifier_scores_higher_than_weak(tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    strong = audit_task(make_task(tmp_path / "a", STRONG), runs=1)
    weak = audit_task(make_task(tmp_path / "b", WEAK), runs=1)
    assert strong.start_rejected and strong.kill_rate > weak.kill_rate


def test_boundary_mutants_are_reported_as_survivors(tmp_path):
    # x < low and x <= low give the same answer, so no test can kill them
    report = audit_task(make_task(tmp_path, STRONG), runs=1)
    assert {m.description for _, m in report.survivors} == {"Lt -> LtE", "Gt -> GtE"}


def test_documented_equivalents_leave_the_score(tmp_path):
    extra = ('[[equivalent]]\nfile = "clamp.py"\nline = 2\nchange = "Lt -> LtE"\nreason = "same value"\n'
             '[[equivalent]]\nfile = "clamp.py"\nline = 4\nchange = "Gt -> GtE"\nreason = "same value"\n')
    report = audit_task(make_task(tmp_path, STRONG, extra=extra), runs=1)
    assert report.accepted == 2 and report.kill_rate == 1.0


def test_already_solved_start_state_fails_the_audit(tmp_path):
    report = audit_task(make_task(tmp_path, STRONG, start=SOLUTION), runs=1)
    assert not report.start_rejected and not report.ok(0.0)


def test_reference_that_fails_stops_the_audit(tmp_path):
    report = audit_task(make_task(tmp_path, "def test_no(): assert False\n"), runs=2)
    assert report.reference_passes == 0 and report.total == 0


def test_hanging_solution_counts_as_rejected(tmp_path):
    task = make_task(tmp_path, STRONG, start="while True: pass\n")
    (task / "task.toml").write_text('name = "clamp"\ntimeout_seconds = 3\n')
    assert audit_task(task, runs=1).start_rejected


@pytest.mark.parametrize("tests,code", [(STRONG, 0), (WEAK, 1)])
def test_cli_exit_code(tmp_path, tests, code, capsys):
    assert main([str(make_task(tmp_path, tests)), "--threshold", "0.6", "--runs", "1"]) == code
    assert "mutants killed" in capsys.readouterr().out
