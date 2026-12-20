# review-implementation review log 1

## Round 1 — 2026-12-20

**Findings**:

tests/test_toolkit_unattended.py:291 — low — The override test registers only `integration`, so it never checks the main use case: a listed marker that is also a registered `*integration` marker (e.g. `mssql_integration`) must not get its own `test@unattended` group and must be filtered out of the remaining groups. Register `mssql_integration` here and assert that only the `unit` and `integration` groups run.

**Decisions**:

tasks

- In the override test at tests/test_toolkit_unattended.py:291, also register `mssql_integration` alongside `integration`, list it in external-markers, and assert that it gets no `test@unattended` group of its own, is excluded from the remaining groups, and that only the `unit` and `integration` groups run.

**Changes**:

applied
applied

## Round 2 — 2026-12-20

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
