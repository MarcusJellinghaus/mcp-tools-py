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

### Step 1: `PythonEnvironment.source` and `via_path` — [step_1.md](./steps/step_1.md)

- [ ] Implementation (tests + production code): `source`/`via_path` fields set in `resolve`, tests in `tests/test_python_environment.py`, architecture doc entry
- [ ] Quality checks (pylint, mypy, pytest `not integration`, format) — fix all issues
- [ ] Commit message prepared

### Step 2: Startup line with every parameter — [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code): `extra={**vars(args), effective_project_dir, effective_log_file}` in `main.main`, `TestStartupLine` in `tests/test_main_args.py`
- [ ] Quality checks (pylint, mypy, pytest `not integration`, format) — fix all issues
- [ ] Commit message prepared

### Step 3: Environment line (`log_environment`) wired into `main.main` — [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code): `log_environment`/`_python_version`/`_pyvenv_version` in `server.py`, call in `main.main`, `tests/test_server.py`, `log_environment` patches + call-order test in `tests/test_main_args.py`, architecture doc entries
- [ ] Quality checks (pylint, mypy, pytest `not integration`, lint-imports, tach, startup-time integration test, format) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
