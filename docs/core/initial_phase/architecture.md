# Core Architecture

This document proposes an architecture for Elevia Core's initial phase. It is a design guide, not a description of implemented code. The [core domain](domain.md) defines the concepts and business rules that the architecture must support.

## Boundaries and Dependencies

Elevia Core is proposed as a **modular monolith** with a pragmatic hexagonal architecture. Domain and application code do not depend on a specific database, filesystem implementation, or user interface. Application ports describe the external capabilities needed by the core; infrastructure adapters implement them.

```text
CLI / Desktop
      |
      v
Public core API
      |
      v
Application services -----> Domain
      |
      v
Application ports <--------- Infrastructure adapters
                             DuckDB and filesystem
```

The composition root connects services to concrete adapters and may depend on both. Other application code uses ports rather than importing adapters. CLI and Desktop use the public core API rather than accessing the database directly. External files remain outside Elevia's storage.

## Components

The following component names describe proposed responsibilities, not implemented classes or fixed interfaces:

```text
Products using the core
├── CLI                             parses text and calls the core API
└── Desktop                         builds criteria and calls the core API

External resources
└── Filesystem                      original files and their state

Elevia Core
├── Public API and composition
├── Domain
│   ├── Object                      abstract resource
│   │   └── OSFileObject            resource imported from an external file
│   ├── Tag                         identity of a concept
│   ├── Branch                      contextual location of a tag
│   ├── Tagging                     object-to-branch assignment
│   ├── AttributeNamespace          group of attribute definitions
│   ├── AttributeDefinition         attribute type and allowed values
│   └── ObjectAttribute             value associated with an object
├── Application services
│   ├── ObjectService               manage objects
│   ├── OSFileObjectService         file import, reads, and availability
│   ├── TagService                  manage tags
│   ├── BranchService               manage branches
│   ├── TaggingService              manage assignments
│   ├── TagBranchTreeService        build the branch tree
│   ├── PreviewService              describe impact and conflicts
│   ├── AttributeNamespaceService   manage namespaces
│   ├── ObjectNamespaceService      assign namespaces to objects
│   ├── AttributeDefinitionService  manage definitions
│   ├── ObjectAttributeService      manage object values
│   └── SearchService               validate criteria and coordinate searches
├── Application ports
│   ├── Repositories                access stored domain data
│   ├── Transactions                coordinate atomic modifications
│   ├── Filesystem                  inspect and read external files
│   └── Search                      execute structured search criteria
└── Infrastructure adapters
    ├── DuckDB
    │   ├── Repositories            persist domain data
    │   ├── Transaction manager     execute atomic modifications
    │   ├── Search adapter          translate criteria into SQL
    │   ├── Schema and migrations   initialize and update storage
    │   └── Seed                    creates Untagged and its root branch
    └── Filesystem adapter          inspect and read external files
```

### Domain

The domain models objects, including `OSFileObject`, tags, branches, taggings, namespaces, attribute definitions, and values. It contains rules that can be checked without external systems. It does not import database drivers, persistence models, filesystem adapters, or interface frameworks.

Application services coordinate rules that require stored data or external state, such as detecting cycles before moving a branch. The domain model and its constraints are described in [domain.md](domain.md).

### Application

Application services coordinate use cases, validation, and persistence. The responsibilities below suggest groupings, not mandatory classes or files.

| Area       | Responsibility                                                                |
| ---------- | ----------------------------------------------------------------------------- |
| Objects    | Import files, manage objects, registered paths, and availability.             |
| Tags       | Manage tags and branches, including moves, deletion, and merges.               |
| Tagging    | Assign, transfer, and remove object-to-branch assignments.                    |
| Attributes | Manage namespaces, definitions, object assignments, and values.              |
| Tree       | Build a representation of the branch tree.                                   |
| Preview    | Describe the impact and conflicts of supported changes before execution.      |
| Search     | Validate structured criteria and coordinate read-only searches.               |

These areas can be implemented by services for objects and file availability, tags, branches, tagging, previews, tree retrieval, namespaces, object namespace assignments, attribute definitions, object attributes, and search. Service names and boundaries are not yet fixed.

### Ports and Infrastructure

Application ports express capabilities needed by services:

- **Repositories:** read and persist domain data, including objects, branches, assignments, namespaces, definitions, and values.
- **Transactions:** coordinate atomic writes and validation of modifications.
- **Filesystem:** inspect external files for import, availability checks, and supported reads.
- **Search:** execute a storage-independent search expression.

DuckDB repository, transaction, and search adapters are proposed for persistence. A filesystem adapter provides access to external files. Database constraints may reinforce domain rules, but adapters must preserve the same observable behavior. Interfaces should represent actual boundaries, not be added to every class by default.

The DuckDB infrastructure also needs schema initialization, migrations, and a seed for the built-in `Untagged` tag and its root branch. Their contracts remain to be defined.

Repository ports can be organized around the data they access. Separate interfaces are proposals, not a requirement to use one class per entity:

| Repository area      | Data accessed                               |
| -------------------- | ------------------------------------------- |
| Objects              | Objects and registered file references.     |
| Tags and branches    | Tags and their contextual branches.         |
| Taggings             | Object-to-branch assignments.               |
| Namespaces           | Namespace definitions and object assignments. |
| Attribute definitions | Definitions and their types.               |
| Object attributes    | Values associated with objects.              |


Database independence still requires an adapter, schema, data migration, and tests when changing storage engines. It separates those changes from domain models and application use cases.

## Operational Flows

### Import and File Access

An import coordinates file inspection, creation of an `OSFileObject` with its registered path, and a branch assignment. The database changes succeed or fail together. The filesystem adapter accesses the original external file; it does not make that file part of the database transaction.

Availability checks use the filesystem adapter and update the object's availability through the application. The scheduling mechanism and notification delivery are not yet specified.

The mechanism for detecting changes during file reads and the retry policy remain open; a check alone cannot guarantee detection of every concurrent change.

### Modifications and Previews

For a modification, the application coordinates validation and the transaction manager executes the plan atomically.

Desktop previews supported structural changes before confirmation. On confirmation, the application rechecks the state and constraints; a stale preview is rejected. CLI commands follow the validation and transaction rules without a general preview or confirmation step, subject to the exceptions and specific requirements in [domain.md](domain.md).

Transaction contracts must account for concurrent writes. Validation performed before a write is not sufficient if concurrent changes can invalidate it. Each adapter must preserve the invariants, including when multiple operations run concurrently.

DuckDB's transaction, concurrency, and constraint behavior must be evaluated against these requirements before implementation. The coordination of access from CLI and Desktop, including separate processes, remains to be designed.

### Detailed Operation Flows

These flows illustrate proposed service responsibilities. The rules and effects of each operation are defined in [domain.md](domain.md). Exact method signatures and repository boundaries remain open. Modification flows use the transaction manager even when omitted from individual diagrams.

```text
Import a file
  CLI / Desktop -> core API -> OSFileObjectService
  -> inspect file -> validate and create object, file reference, and tagging
  -> repositories -> DuckDB

Assign an object to a branch
  CLI / Desktop -> core API -> TaggingService.assign
  -> validate object and branch -> tagging repository -> DuckDB

Transfer an object between branches
  CLI / Desktop -> core API -> TaggingService.transfer
  -> validate existing source and destination -> tagging repository -> DuckDB

Remove an assignment
  CLI / Desktop -> core API -> TaggingService.remove
  -> validate -> tagging repository -> DuckDB

Create a branch
  CLI / Desktop -> core API -> BranchService.create
  -> validate parent and branch constraints -> branch repository -> DuckDB

Move a branch in Desktop
  Desktop -> core API -> PreviewService -> impact and conflicts
  -> user confirmation -> BranchService.move -> revalidate state and constraints
  -> branch repository -> DuckDB

Move a branch in CLI
  CLI -> core API -> BranchService.move -> validate state and constraints
  -> branch repository -> DuckDB

Delete a branch
  CLI / Desktop -> core API -> BranchService.delete
  -> validate -> branch repository -> DuckDB

Delete a tag
  CLI / Desktop -> core API -> TagService.delete
  -> validate branches -> tag and branch repositories -> DuckDB

Rename an object or tag
  CLI / Desktop -> core API -> ObjectService.rename / TagService.rename
  -> validate -> object or tag repository -> DuckDB

Remove an object
  CLI / Desktop -> core API -> ObjectService.remove
  -> repositories -> DuckDB

Check file availability
  availability check -> filesystem port -> OSFileObjectService
  -> update availability when needed -> object repository -> DuckDB
  -> notify the user when applicable
```

```text
Create a namespace
  CLI / Desktop -> core API -> AttributeNamespaceService.create
  -> validate -> namespace repository -> DuckDB

Create an attribute definition
  CLI / Desktop -> core API -> AttributeDefinitionService.create
  -> validate definition, type, and namespace when specified
  -> definition repository -> DuckDB

Assign a namespace to an object
  CLI / Desktop -> core API -> ObjectNamespaceService.assign
  -> validate object and namespace -> namespace assignment repository -> DuckDB

Set an attribute value
  CLI / Desktop -> core API -> ObjectAttributeService.set
  -> find definition, check namespace assignment when required, validate value
  -> object attribute repository -> DuckDB

Unset an attribute value
  CLI / Desktop -> core API -> ObjectAttributeService.unset
  -> object attribute repository -> DuckDB

Delete a namespace
  CLI / Desktop -> core API -> AttributeNamespaceService.delete
  -> repositories -> DuckDB

Delete an attribute definition
  CLI / Desktop -> core API -> AttributeDefinitionService.delete
  -> repositories -> DuckDB
```

### Search and Tree

Search and tree retrieval are read-only and do not pass through the transaction manager. The CLI parses its text input into structured criteria; Desktop constructs criteria from its interface. Both pass those criteria to the core API. Parsing the CLI syntax is not a core responsibility.

```text
CLI text -> CLI parser ----\
                            -> structured criteria -> core search service
Desktop interface ---------/                              |
                                                          v
                                                    search port
                                                          |
                                                          v
                                            DuckDB adapter -> SQL -> results
```

The core validates criteria and obtains metadata needed to interpret attribute types. The DuckDB adapter translates the criteria into SQL. Neither CLI nor Desktop needs to generate SQL. Search results and errors must follow the rules in [domain.md](domain.md).

Tree retrieval reads branches through a repository and builds the branch tree for the caller. It does not modify branch structure or assignments.

```text
View the branch tree
  CLI / Desktop -> core API -> TagBranchTreeService
  -> branch repository -> DuckDB -> tree structure

Search objects
  CLI parser / Desktop interface -> structured criteria -> core API
  -> SearchService -> search port -> DuckDB adapter -> SQL -> results
```

## Proposed Code Structure

The following layout groups responsibilities. It does not require creating empty files in advance; modules can be split when their contents justify it.

```text
python/core/
├── pyproject.toml
└── src/elevia_core/
    ├── __init__.py              # Public exports
    ├── core.py                  # Composition and service access
    ├── errors.py                # Public errors
    ├── domain/
    │   ├── objects.py
    │   ├── tags.py
    │   └── attributes.py
    ├── application/
    │   ├── ports/
    │   │   ├── repositories.py
    │   │   ├── transactions.py
    │   │   ├── filesystem.py
    │   │   └── search.py
    │   ├── objects.py
    │   ├── tags.py
    │   ├── tagging.py
    │   ├── attributes.py
    │   ├── tree.py
    │   ├── preview.py
    │   └── search.py            # Structured criteria and search service
    └── infrastructure/
        ├── paths.py
        ├── filesystem.py
        └── duckdb/
            ├── database.py
            ├── repositories.py
            ├── transactions.py
            ├── search.py
            ├── schema.sql
            ├── migrations.py
            └── seed.py
```

Exact class names, method signatures, data types, and module boundaries remain to be designed.
