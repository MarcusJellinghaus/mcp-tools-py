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

<!-- Tasks populated from pr_info/steps/ by prepare_task_tracker -->

### Step 1: New `check_instructions` fragment + test + upgrade note — [step_1.md](./steps/step_1.md)

- [x] Implementation: add `test_check_instructions_rules` (confirm it fails), replace `check_instructions` in `PythonToolkit.prompt_fragments()`, add upgrade-note entry
- [x] Quality checks: mypy, ruff, pytest (`tests/test_toolkit.py`, then full unit suite once) — fix all issues
- [x] Commit message prepared

### Step 2: This repo's check-workflow docs (CLAUDE.md, CONTRIBUTING.md, architecture.md) — [step_2.md](./steps/step_2.md)

- [ ] Implementation: apply the documentation edits to `.claude/CLAUDE.md`, `CONTRIBUTING.md`, `docs/architecture/architecture.md`
- [ ] Quality checks: ruff, full unit suite once — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the plan and fix any findings
- [ ] PR summary prepared
