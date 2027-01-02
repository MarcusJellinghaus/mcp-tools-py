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

### Step 1: Shared test setup and tests that belong to no operation

[Details](./steps/step_1.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 2: Rename symbol

[Details](./steps/step_2.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 3: Move module

[Details](./steps/step_3.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: Move symbol, finish the split

[Details](./steps/step_4.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 5: Split `_move_symbol_impl`

[Details](./steps/step_5.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues, including ruff `C901` on `src/mcp_tools_py/refactoring` (`_move_symbol_impl` no longer reported)
- [ ] Commit message prepared

## Pull Request

- [ ] PR review
- [ ] PR summary prepared
