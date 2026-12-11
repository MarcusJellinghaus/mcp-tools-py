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

### Step 1: The pytest runner stops logging exit 5 — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 2: Pure diagnosis of an empty marker group: `diagnose_group` — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest) — fix all issues
- [x] Commit message prepared

### Step 3: One diagnostic collection: `collect_markers.py` + `collect_marks` — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (mypy, ruff, pytest, lint-imports, vulture) — fix all issues
- [x] Commit message prepared

### Step 4: `run_unattended` logs one WARNING per empty integration group — [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (mypy, ruff, pytest) — fix all issues
- [ ] Commit message prepared

### Step 5: `verify("test")` reports empty marker groups as `warning` rows — [step_5.md](./steps/step_5.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (mypy, ruff, pytest) — fix all issues
- [ ] Commit message prepared

### Step 6: Docs — [step_6.md](./steps/step_6.md)

- [ ] Implementation (architecture.md, upgrade-notes.md, pyproject-configuration.md)
- [ ] Quality checks (full unit suite, mypy, ruff) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
