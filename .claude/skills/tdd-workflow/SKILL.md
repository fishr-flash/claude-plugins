---
name: tdd-workflow
description: Runs an iterative test-driven development workflow in which separate subagents write tests and implement functionality, the orchestrator verifies integrity of approved tests and every result independently, and each subagent gets the most economical capable model. Use only when the user explicitly invokes /tdd-workflow for a multi-step implementation, a new tool, script or hook, a non-trivial bug fix, or a refactoring with regression risk.
disable-model-invocation: true
metadata:
  status: experimental
---

# TDD Workflow

> **Status: experimental.** Integrity of approved tests is verified by detection
> (Git or SHA-256), not enforced by access control. See *Test Integrity*.

## Objective

Reliable, controllable, observable and resource-efficient multi-step development.
Reliability comes first: resource optimization never compromises the quality of
implementation or verification.

## Scope

- Apply the workflow only to the task for which the user invoked `/tdd-workflow`.
  Do not extend it to other or follow-up tasks unless the user invokes it again.
- The task must allow automated testing and decomposition into functional
  iterations. If it does not, or if it is a simple change that needs no
  multi-step development, say so and ask the user how to proceed.

## Roles

- **You — orchestrator.** Analyze requirements, define architecture, decompose
  the task, define acceptance criteria, review delegated work, decide between
  iterations and perform final acceptance.
- **Test subagent.** Writes tests through the Agent tool. Does not implement the
  functionality under test.
- **Implementation subagent.** A separate subagent that implements and refactors
  functionality. Does not modify protected files or redefine acceptance criteria.

Follow CLAUDE.md and CONTRIBUTING.md throughout. They govern commits, pushes,
tags, reporting and project standards.

## Preparation

1. Analyze the requirements and the current project state.
2. Identify affected components and dependencies.
3. Run existing tests and record the results. Report pre-existing failures; do
   not fix unrelated issues silently.
4. Draft an implementation plan and overall completion criteria. Revise the plan
   after each iteration.

## Development Cycle

### 1. Define the Iteration

Specify the objective, scope of changes, functional requirements, constraints,
verifiable acceptance criteria and expected test scenarios. Choose a meaningful,
independently verifiable increment of functionality.

### 2. RED — Create Tests

Delegate test creation to the test subagent with explicit requirements, expected
behavior, edge cases and acceptance criteria.

Review the tests yourself for alignment with requirements, adequate scenarios,
correct expected results, coverage of failure conditions and preservation of
existing assertions.

Run the tests yourself. New tests must fail for the expected reasons; previously
passing tests must still pass. Unrelated failures, broken test infrastructure
or incorrect assertions are not a valid RED result.

### 3. Record the Test Baseline

After approving the tests, record the Test Baseline before delegating
implementation. The baseline fixes the **content and membership** of the
protected file set:

- test files and fixtures;
- test runner configuration;
- verification scripts and quality gate configuration.

Record it with one of the following, run over the complete list of protected
paths and directories so that added and removed files are detected too:

- **SHA-256:** `find <protected paths> -type f ! -path '*/__pycache__/*' -exec shasum -a 256 {} + | sort -k 2`
- **Git:** `git hash-object <protected files>` together with the file list. It
  works for uncommitted files and writes nothing to the repository.

Keep the output in the session context. Verification re-runs the same command
and compares the output exactly.

Do not create commits to record the baseline.

### 4. GREEN — Implement Functionality

Delegate implementation to the implementation subagent. Provide the iteration
requirements, approved acceptance criteria, authorized scope of changes,
architectural constraints, the approved tests and the verification commands.

State that protected files must not be modified. The subagent implements only
the required functionality, runs the relevant tests, preserves previously
verified behavior and reports unresolved problems.

### 5. REFACTOR — Improve Implementation

Review the implementation for unnecessary complexity, duplication, readability,
architectural consistency and compliance with project standards. Delegate
necessary improvements without changing required behavior or protected files.
Skip this step when no meaningful improvement is needed.

### 6. Independent Verification

Subagent reports are claims, not evidence. After every delegated task verify
yourself, with deterministic tools where possible:

- the Test Baseline: same protected paths, same hashes, no added or removed files;
- no changes outside the authorized scope;
- new and previously passing tests pass;
- static analysis and project checks pass, where configured;
- architectural constraints and project standards are met.

### 7. Review and Decide

Accept the iteration and define the next one; return the implementation for
correction (see *Retry Limit*); revise the tests, the architecture or the plan;
investigate unexpected behavior; or stop and report a blocker. Do not start the
next iteration before the current one is accepted.

## Test Integrity

Approved tests and verification infrastructure are protected acceptance criteria.
The implementation subagent must not, on its own initiative, modify or remove
tests, disable test execution, weaken assertions, alter expected results,
modify fixtures to hide defects, change test discovery, weaken quality gates or
modify the Test Baseline.

**Detection is not protection.** The Agent tool cannot restrict which files a
subagent writes, so this workflow does not prevent changes to protected files;
it detects them by comparing against the Test Baseline. Do not claim that tests
are protected from modification. Claim only that their integrity was verified,
and only after the comparison succeeds.

If verification finds an unauthorized change to a protected file, **reject the
result** even if all tests pass, and count the attempt under the *Retry Limit*.
Before any retry, restore the protected files to the recorded content, for
example with `git checkout -- <paths>` for committed files, and confirm the
hashes match the baseline. Hashes detect a change but cannot undo it: if the
recorded content cannot be recovered, stop and report it to the user.

If an approved test is incorrect:

1. Evaluate the reported contradiction yourself and decide whether the test or
   the implementation is wrong.
2. If the test is wrong, delegate the correction to the test subagent, review it,
   confirm RED where applicable and record a new Test Baseline.
3. Resume implementation.

Never weaken acceptance criteria merely to make tests pass.

## Retry Limit

Each delegated task gets one initial attempt and **at most two retries**.

Before each retry, find the cause and change something: clarify requirements,
add missing context, adjust decomposition or choose a more capable model. Do
not repeat an attempt unchanged.

After the second unsuccessful retry, or earlier if there is no meaningful
progress, stop correction attempts for that task. Revise the requirements,
decomposition or plan and start it as a new iteration, or stop and report the
blocker to the user. Never loop on corrections indefinitely.

## Model Selection

Give each delegated task the most economical available model that can complete
it reliably. Consider task complexity, clarity of requirements, required
reasoning, risk of errors, previous subagent performance and the cost of failed
attempts. Use less expensive models for well-defined tasks and more capable
models for deep reasoning, architecture or complex problem solving; escalate
when a cheaper model fails.

Keep delegated context focused on the task. Avoid unnecessary delegation and
coordination. Use deterministic tools instead of a model for work that needs no
reasoning.

## Iteration Log

Keep a compact log in this session; do not create files or other logging
infrastructure for it. Add an entry for every iteration and update it after each
delegated task:

- objective and acceptance criteria;
- subagents, models and attempts used;
- RED, GREEN and regression results;
- Test Baseline identifier and integrity verification result;
- modified files;
- problems found and corrective actions;
- acceptance decision with rationale and plan changes.

Mark each result as **verified** (you ran the check) or **reported** (a subagent's
claim). List skipped, unavailable and failed checks explicitly.

## Completion

The task is complete only when all agreed requirements are satisfied, all
iterations are accepted, the integrity of approved tests has been verified, all
required automated checks pass, project standards are met, no unauthorized
changes remain and you have performed the final review.

Report the implemented functionality, the iteration log summary, verification
results, remaining limitations and risks, and checks that need the user's
participation.
