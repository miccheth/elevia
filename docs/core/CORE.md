# Core Design

This document proposes the structure of Elevia Core's initial phase. It is a
design guide, not a description of implemented code. Behavior and data details
remain governed by [Business Rules](BUSINESS_RULES.md), [Database Schema](DATABASE_SCHEMA.md),
and [Query](QUERY.md).

## Architecture

Elevia Core is a modular monolith using a pragmatic hexagonal architecture.
Domain and application code must not depend on a specific database, filesystem
implementation, or user interface. Ports describe the external capabilities
the application needs; adapters implement them.

```text
                   Public core API
                         |
                         v
                 Application services
                  |              |
                  v              v
              Domain           Ports
                                 ^
                                 | implemented by
                         Infrastructure adapters
                         SQLite and filesystem
```

The composition root connects application services to concrete adapters. It is
allowed to know both. The rest of the application does not import adapters.
CLI and desktop applications use the public API rather than accessing the
database directly.

## Proposed Structure

```text
python/core/
├── pyproject.toml
├── src/elevia_core/
│   ├── __init__.py              # Public exports
│   ├── core.py                  # Composition and service access
│   ├── errors.py                # Public errors
│   ├── domain/
│   │   ├── objects.py
│   │   ├── tags.py
│   │   └── attributes.py
│   ├── application/
│   │   ├── ports/
│   │   │   ├── repositories.py
│   │   │   ├── transactions.py
│   │   │   ├── filesystem.py
│   │   │   └── search.py
│   │   ├── objects.py
│   │   ├── tags.py
│   │   ├── tagging.py
│   │   ├── attributes.py
│   │   ├── tree.py
│   │   ├── preview.py
│   │   └── query/
│   │       ├── parser.py
│   │       ├── expressions.py
│   │       └── service.py
│   └── infrastructure/
│       ├── paths.py
│       ├── filesystem.py
│       └── sqlite/
│           ├── database.py
│           ├── repositories.py
│           ├── transactions.py
│           ├── search.py
│           ├── schema.sql
│           ├── migrations.py
│           └── seed.py
```

These paths group responsibilities; they are not a requirement to create empty
files in advance. Split modules when their contents justify it. Exact class
names, method signatures, and data types remain to be designed against the
existing specifications.

## Domain

The domain defines Elevia's concepts and rules that can be checked without
access to external systems:

- `objects.py`: the abstract `Object` and `LocalFileObject`.
- `tags.py`: `Tag`, `Branch`, and `Tagging`.
- `attributes.py`: namespaces, attribute definitions, and values.

The domain does not import database drivers, ORM models, filesystem adapters,
or interface frameworks. Rules requiring stored data, such as detecting a
cycle before moving a branch, are coordinated by application services using
ports.

## Application

Application services coordinate use cases, validation, and persistence:

| Module | Responsibility |
| --- | --- |
| `objects.py` | Import files and manage objects and their availability. |
| `tags.py` | Manage tags and branches. |
| `tagging.py` | Assign, transfer, and remove object-to-branch assignments. |
| `attributes.py` | Manage namespaces, definitions, assignments, and values. |
| `tree.py` | Build the branch tree. |
| `preview.py` | Describe the impact of supported changes before execution. |
| `query/` | Parse, validate, and execute read-only searches. |

For example, importing a file coordinates creation of the object, its file
reference, and its branch assignment. All database changes for the operation
must succeed or fail together. A preview does not replace validation when a
change is applied: state and constraints must be checked again.

## Ports and Adapters

Application ports express capabilities required by the services:

- **Repositories:** read and persist objects, tags, branches, assignments,
  namespaces, definitions, and attribute values.
- **Transactions:** coordinate atomic writes and the validation required by
  the business rules.
- **Filesystem:** inspect external files and provide the information needed
  for import, availability checks, and supported reads.
- **Search:** execute a database-independent search expression.

SQLite repository, transaction, and search adapters implement those ports.
The filesystem adapter implements file access. Application services use the
ports, not SQL or concrete adapter classes. Define interfaces where a real
boundary exists rather than adding an interface for every class.

Transaction contracts must specify how validation, concurrent writes, and
database constraints preserve invariants. Checks made before a write alone
are not enough if concurrent changes can invalidate them. Adapter-specific
constraints may reinforce rules, but each implementation must preserve the
same observable behavior.

## Search

Search semantics and syntax are independent of the storage engine:

```text
Query text -> parser -> storage-independent expression
                               |
                               v
                         search port
                               ^
                               | implemented by
                       SQLite search adapter -> SQL -> results
```

The application validates expressions and coordinates any metadata needed to
interpret attribute types. The adapter translates the expression into its own
query mechanism. Searches remain read-only and must follow the error and result
semantics in [Query](QUERY.md).

[Core Architecture](CORE_ARCHITECTURE.md) currently describes direct SQL
generation by `QueryParser`. That flow needs revision before implementation
to match the database-independent design proposed here.

## Files and Data Location

Import records a reference to the original external file; it does not copy,
move, modify, or delete it. An unavailable file remains registered and
searchable. If a read detects a concurrent change, its result is discarded;
the detection mechanism and retry policy remain unspecified.

The core chooses a default user-data directory appropriate to the operating
system and may accept an explicit location for tests or configuration. User
data is separate from the program installation. Exact paths and configuration
options remain to be decided.

## Public API and Lifecycle

The public API provides access to services and stable errors. A proposed
entry point constructs the default adapters, initializes the database as
needed, and releases resources when finished:

```python
from elevia_core import open_core

with open_core() as core:
    core.tags.create("Work")
```

This example illustrates the intended usage; it is not an implemented API.
Initialization, migration, failure handling, and resource lifecycle need
explicit contracts before implementation.

## Verification

- Test domain rules without database or filesystem access.
- Test application use cases against test implementations of ports, including
  failures and atomic operations.
- Test SQLite repositories, constraints, transactions, migrations, and search
  against a test database.
- Test adapter contracts for consistent behavior, including concurrent writes
  and query semantics where applicable.
- Test public initialization and resource cleanup, including failure paths.

Database independence does not remove the need for a new adapter, schema,
data migration, and tests when changing storage engines. It keeps those changes
separate from domain models and application use cases.
