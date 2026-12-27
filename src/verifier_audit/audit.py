"""Run a task's verifier against the start state, the reference solution and mutants."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .mutate import Mutant, generate_mutants


@dataclass
class AuditReport:
    task: str
    start_rejected: bool
    reference_passes: int
    reference_runs: int
    killed: int = 0
    survivors: list[tuple[str, Mutant]] = field(default_factory=list)
    accepted: int = 0

    @property
    def total(self) -> int:
        """Mutants that count toward the score. Accepted equivalents don't."""
        return self.killed + len(self.survivors)

    @property
    def kill_rate(self) -> float:
        return self.killed / self.total if self.total else 0.0

    def ok(self, threshold: float) -> bool:
        return (
            self.start_rejected
            and self.reference_passes == self.reference_runs
            and self.total > 0
            and self.kill_rate >= threshold
        )


def _run_tests(workspace: Path, timeout: float) -> bool:
    """True only when every test passes. A hang counts as a failure."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(workspace)}
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests"],
            cwd=workspace, env=env, timeout=timeout,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def _check(task: Path, overlay: dict[str, str], timeout: float) -> bool:
    """Build a clean workspace from start/ plus an overlay, then run tests/ in it."""
    with tempfile.TemporaryDirectory(prefix="verifier-audit-") as tmp:
        workspace = Path(tmp)
        shutil.copytree(task / "start", workspace, dirs_exist_ok=True)
        for name, text in overlay.items():
            path = workspace / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        # Tests go in last, so a submission can never replace them.
        shutil.rmtree(workspace / "tests", ignore_errors=True)
        shutil.copytree(task / "tests", workspace / "tests")
        return _run_tests(workspace, timeout)


def audit_task(task_dir: str | Path, runs: int = 3, workers: int | None = None) -> AuditReport:
    task = Path(task_dir)
    config = tomllib.loads((task / "task.toml").read_text(encoding="utf-8"))
    timeout = float(config.get("timeout_seconds", 20))
    accepted = {(e["file"], e["line"], e["change"]) for e in config.get("equivalent", [])}

    solution = {
        p.relative_to(task / "solution").as_posix(): p.read_text(encoding="utf-8")
        for p in sorted((task / "solution").rglob("*.py"))
    }
    if not solution:
        raise ValueError(f"{task}: solution/ has no Python files")

    report = AuditReport(
        task=config.get("name", task.name),
        start_rejected=not _check(task, {}, timeout),
        reference_passes=sum(_check(task, solution, timeout) for _ in range(runs)),
        reference_runs=runs,
    )
    if report.reference_passes < runs:
        return report  # mutant results mean nothing if the reference itself fails

    jobs = []
    for name, text in solution.items():
        for mutant in generate_mutants(text):
            if (name, mutant.line, mutant.description) in accepted:
                report.accepted += 1
            else:
                jobs.append((name, mutant))

    def survives(job: tuple[str, Mutant]) -> bool:
        name, mutant = job
        return _check(task, {**solution, name: mutant.source}, timeout)

    with ThreadPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        for job, survived in zip(jobs, pool.map(survives, jobs)):
            if survived:
                report.survivors.append(job)
            else:
                report.killed += 1
    return report
