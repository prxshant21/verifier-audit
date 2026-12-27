# verifier-audit

Checks whether the tests in a coding-agent benchmark task can tell a right answer from a wrong one.

A task is only as good as its verifier. If the tests accept a subtly broken solution, the benchmark
rewards models for wrong code. `verifier-audit` answers three questions about a task:

1. **Does the unsolved start state fail?** If not, an agent passes by doing nothing.
2. **Does the reference solution pass every time?** It is run several times to catch flaky tests.
3. **Do small faults in the reference get caught?** It plants one bug at a time (a flipped comparison,
   an off-by-one, a removed `not`, a dropped return value) and counts how many the tests reject.

## Use

```bash
pip install git+https://github.com/prxshant21/verifier-audit
verifier-audit path/to/task --threshold 0.9
```

Output for a small `clamp` task:

```
FAIL  clamp
      start state rejected   yes
      reference accepted     1/1 runs
      mutants killed         3/5 (60%)
      survived: clamp.py:2  Lt -> LtE
      survived: clamp.py:4  Gt -> GtE
```

The exit code is 1 if any task fails, so it works as a CI check. For real tasks, see
[agent-bench-tasks](https://github.com/prxshant21/agent-bench-tasks).

## Task layout

```
my-task/
  task.toml        name and timeout_seconds
  instruction.md   what the agent is asked to do
  start/           files the agent begins with
  solution/        reference files, laid over start/
  tests/           pytest verifier, hidden from the agent
```

## Equivalent mutants

Some mutants behave exactly like the original, so no test can reject them. Both survivors above are
like that: when `x == low`, returning `x` or `low` gives the same value. Record such cases with a reason, and
they leave the score:

```toml
[[equivalent]]
file = "clamp.py"
line = 2
change = "Lt -> LtE"
reason = "x and low are equal at the boundary"
```

## Limits

- Python solutions and pytest verifiers only.
- Mutants are single small faults. A high kill rate doesn't prove a verifier can't be gamed, for example by
  hard-coding expected outputs.
- Code runs in a temporary folder, **not a sandbox**. Only audit tasks you trust.

## Tests

```bash
pip install -e . && pytest
```
