# Initial Phase Implementation Guide

This guide turns the initial-phase specifications into an order of work for
implementing Elevia Core and the CLI. It is a plan, not a record of completed
work. Inspect the existing code and tests before starting a task, including
uncommitted changes. Do not replace working code merely to match this sequence.

## Scope and sources

The initial phase organizes local files through objects, tags, branches, and
attributes, and provides deterministic searches. The CLI uses the public Core
API. Space, semantic search, content analysis, and other advanced-phase
features are outside this guide's scope.

Read the relevant specifications before each task:

| Source | Purpose |
| --- | --- |
| [README](../../README.md) | Project direction, initial-phase scope, and terminology. |
| [Core Design](CORE.md) | Proposed module boundaries, ports, adapters, and verification strategy. |
| [Core Architecture](CORE_ARCHITECTURE.md) | Proposed services and operational flows. |
| [Business Rules](BUSINESS_RULES.md) | Domain invariants, file behavior, transactions, and validation. |
| [Database Schema](DATABASE_SCHEMA.md) | Persistent entities, relationships, and constraints. |
| [Query](QUERY.md) | Search grammar, validation, and result semantics. |
| [CLI Commands](../cli/CLI_COMMANDS.md) | Command syntax and user-visible behavior. |

These documents contain proposals and unresolved decisions, not proof of an
implemented API. Do not silently choose between conflicting specifications.
Report the conflict and ask for a decision before implementing the affected
behavior. In particular:

- `CORE.md` proposes a storage-independent search expression and a search
  adapter; `CORE_ARCHITECTURE.md` describes a parser that generates SQL.
  Resolve this before implementing the search pipeline.
- The transaction section of `BUSINESS_RULES.md` says every operation passes
  through the transaction manager, while its query rules and `QUERY.md` say
  searches are read-only and do not use it. Clarify the wording before
  implementing the affected contract.
- File-change detection, retry policy, data locations, initialization, and
  lifecycle contracts are identified as open decisions in `CORE.md`. Resolve
  the decisions needed by a task before implementing them.

## Working rules

1. Read `AGENTS.md` and the specifications relevant to the requested task.
   Inspect existing implementation and tests before choosing what to build.
2. Work on one small, observable behavior at a time. Define its acceptance
   cases from the specifications, implement it, and run the relevant tests.
   Do not treat a later stage as permission to implement unrelated features.
3. Keep domain and application code independent of SQLite, filesystem
   adapters, and user interfaces. Define ports for real boundaries, not every
   class. The composition root connects concrete adapters to services.
4. Enforce invariants in the appropriate layers. Test atomic failure and
   concurrent writes where relevant; a validation performed only before a
   write cannot by itself protect against concurrent changes.
5. Preserve existing behavior and user data. Import references external files;
   Elevia must not copy, modify, move, or delete the originals.
6. Add focused tests for success, invalid input, and relevant failure paths.
   Use temporary databases and files. Run broader tests when shared behavior
   changes; report what was run and any checks that could not be run.
7. Avoid placeholder modules, speculative abstractions, and unsupported
   features. Keep identifiers, comments, docstrings, and documentation in
   English. Ask when required behavior is unspecified rather than inventing it.

## Python workspace

Run Python workspace commands from the `python/` directory. To synchronize all
workspace packages:

```bash
cd python
uv sync --all-packages
```

## Suggested implementation order

The stages describe dependencies, not a mandate to complete a stage in one
change. Add a thin CLI path when a Core behavior is ready, rather than
duplicating its rules in the CLI. Apply the full specifications to each
implemented operation, even when later stages contain related features.

### 1. Execution and test foundation

- **Read:** `CORE.md`, the workspace and package configuration, and existing
  tests and code.
- **Build:** only the setup needed to run focused tests and construct the Core
  with isolated test storage. Resolve initialization and lifecycle decisions
  before making them public contracts.
- **Done when:** tests can run without touching real user data, and startup,
  cleanup, and failure paths introduced by the task are covered.

### 2. Tags and branches

- **Read:** tag, branch, and transaction rules; database schema; tag and path
  CLI commands.
- **Build:** persistence and use cases for the system `Untagged` tag and root
  branch, tag management, branch creation, movement, deletion, and tree
  retrieval. Implement only the commands supported by completed use cases.
- **Done when:** tests cover unique names and branches, stable identities,
  system-tag restrictions, both branch and tag-identity cycles, rejected
  deletion, reserved name characters, and atomic failures. Existing data remains intact on failure.

### 3. File objects and assignments

- **Read:** file import, object and tagging rules; schema; object and tagging
  CLI commands.
- **Build:** file import and object management, branch assignment, transfer,
  and removal. Make object creation, file reference, and initial assignments
  atomic. Implement availability and file reads only after their required
  contracts are settled.
- **Done when:** tests cover multiple contexts, the `Untagged` fallback,
  rejected transfers, unavailable files remaining searchable, rollback, and
  preservation of the original file. Detected inconsistent reads must not be
  accepted as successful.

### 4. Attribute vocabulary and values

- **Read:** namespace, definition, and object-attribute rules; schema; relevant
  CLI commands.
- **Build:** namespace and definition management, namespace assignment, and
  typed attribute values, including free attributes, enums, and typed lists.
- **Done when:** tests cover definition and assignment prerequisites, type and
  enum and list validation, list membership, empty lists, NULL and unset behavior, uniqueness, deletion effects, and
  independence from branch assignments. Test reserved characters in namespace
  names and attribute keys.

### 5. Deterministic search

- **Read:** `QUERY.md`, query rules, `CORE.md`, schema, and CLI search syntax.
  Resolve the search architecture and transaction wording conflicts first.
- **Build:** query parsing, validation, and execution for tag paths, attributes,
  and logical combinations, using the agreed architecture.
- **Done when:** tests cover descendant and contextual matches, `tag:*`, typed
  comparisons, logical operators, duplicate elimination, missing definitions,
  explicit errors, and read-only behavior. Invalid queries never return partial
  results. Cover quoted full paths with spaces, empty components, reserved
  characters, and attribute paths with more than two components.

### 6. CLI integration and remaining initial-phase work

- **Read:** `CLI_COMMANDS.md`, the relevant Core specifications, and the
  maintenance section of the README.
- **Build:** remaining specified CLI commands through the public Core API.
  Review maintenance and preview requirements separately; request clarification
  where their behavior or scope is not specified. Do not assume Desktop is part
  of this CLI milestone.
- **Done when:** implemented commands have end-to-end tests covering persisted
  state, output and errors, and transactional failures. Identify any specified
  commands or maintenance behaviors still missing rather than claiming the
  entire initial phase is complete.

## Completion check

For each requested task, report the behavior implemented, tests run and their
results, unresolved decisions, and any relevant work left unfinished. A stage
is complete only when its applicable acceptance cases pass; completing this
guide does not imply that the broader project or advanced phase is complete.
