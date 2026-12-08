# Task Status Tracker

## Instructions for LLM

This tracks **Feature Implementation** consisting of multiple **Tasks**.

**Summary:** See [summary.md](./steps/summary.md) for implementation overview.

**How to update tasks:**

1. Change [ ] to [x] when implementation step is fully complete (code + checks pass)
2. Change [x] to [ ] if task needs to be reopened
3. Add brief notes in the linked detail files if needed
4. Keep it simple - just GitHub-style checkboxes

**Task format:**

- [x] = Task complete (code + all checks pass)
- [ ] = Task not complete
- Each task links to a detail file in steps/ folder

---

## Tasks

### Step 1: Test capture helper (no behaviour change) — [step_1.md](./steps/step_1.md)

- [x] Implementation: `tests/_tool_capture.py` + `tests/test_tool_capture.py`; migrate capture sites; convert 17 async tests in `test_server_params.py` to plain `def`
- [x] Quality checks (pylint, mypy, full pytest incl. integration) — fix all issues
- [x] Commit message prepared

### Step 2: Async offload, per-key locks, busy reply, cancellation — [step_2.md](./steps/step_2.md)

- [x] Implementation: tests in `tests/test_output_guard.py` + new `tests/test_tool_concurrency.py`; `GuardedMCP` async wrapper, `TOOL_LOCK_KEYS`, `_busy_message`, cancellation in `mcp_protocols.py`
- [x] Quality checks (pylint, mypy, full pytest) — fix all issues
- [x] Commit message prepared

### Step 3: Generated wait-limit line in locked tools' descriptions — [step_3.md](./steps/step_3.md)

- [ ] Implementation: tests in `tests/test_output_guard.py`; `_lock_doc_line` and `_append_paragraph` in `mcp_protocols.py`
- [ ] Quality checks (pylint, mypy, full pytest) — fix all issues
- [ ] Commit message prepared

### Step 4: Docstring corrections and documentation — [step_4.md](./steps/step_4.md)

- [ ] Implementation: rope docstrings (`rope_tools.py`, `refactoring/__init__.py`, `rope_cli.py`); `architecture.md`, `upgrade-notes.md`, manual `TEST_PLAN.md`
- [ ] Quality checks (pylint, mypy, pytest not integration) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review full branch diff against `main`, address findings
- [ ] PR summary prepared
