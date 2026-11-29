# Core Domain

This document describes the proposed domain model and business rules for Elevia's initial phase.

## Objects (R1–R7)

An **object** represents a resource and has an independent, unique identity. It has a required name used as a label; different objects may have the same name.

- **R1:** Every registered object has at least one tagging. If no branch is selected, the object is assigned to the root branch of the built-in `Untagged` tag.
- **R2:** Renaming an object does not change its identity or associations.
- **R3:** Updating the registered file path preserves the object's identity and requires user confirmation.
- **R4:** `is_available = False` indicates an unavailable file. The object remains registered and searchable. When the file becomes accessible again, Elevia automatically sets `is_available = True` and notifies the user if they have chosen to receive notifications.
- **R5:** Removing an object deletes its Elevia associations and attributes, not the original file.
- **R6:** Elevia does not modify, move, or delete original files. It stores references to them and reads them at their registered paths.
- **R7:** Removing an object affects only Elevia's logical layer; it does not modify or delete the original resource.

## OSFileObject (R75–R78)

In the initial phase, objects are created by importing files as `OSFileObject` instances.

- **R75:** Import registers a reference to the original external file. Elevia reads the file at its registered path without copying, moving, modifying, or deleting it. Subsequent reads use the original file, not a stored snapshot.
- **R76:** If a change is detected during a read, Elevia discards that read's results and retries or reports an error. A read detected as inconsistent must not be treated as successful.
- **R77:** If the file is moved, deleted, or inaccessible, its object remains registered and searchable and is marked unavailable.
- **R78:** Removing the object does not affect the original file.

## Tags (R8–R15)

A **tag** represents a concept with a stable identity and a unique name. The tag registry contains the tags available for organizing resources. A tag can be reused in multiple contexts.

- **R8:** Tag names are unique and case-insensitive.
- **R9:** Every tag has a root branch. The tag can also appear in branches under other tags.
- **R10:** Renaming a tag does not break assignments to its branches.
- **R11:** A tag can be deleted only after all its non-root branches have been resolved. Its empty root branch is removed with the tag.
- **R12:** Retiring a tag does not automatically create an alias.
- **R13:** `Untagged` is a built-in system tag created with its root branch. A system tag can have only its root branch and cannot be used to create additional branches.
- **R14:** A system tag cannot be renamed, deleted, or used as the source of a merge.
- **R15:** `Untagged` is a real branch assignment, not a shortcut for an object without assignments. Its root branch is assigned when an object's last tagging is removed.

## Branches (R16–R24)

A **branch** represents a contextual location and has its own stable identity. Each branch references exactly one tag and has either one parent branch or no parent, if it is a root. Branches form a tree structure with multiple roots.

For example, `Work → Ferrari` and `Interests → Ferrari` use the same `Ferrari` tag in different contexts. Their descendants are defined separately.

- **R16:** A branch has at most one parent.
- **R17:** A root branch has no parent, represented by `parent_id = NULL`.
- **R18:** A tag has exactly one root branch.
- **R19:** The same tag can appear at most once under the same parent branch.
- **R20:** The same tag can have multiple branches in different contexts.
- **R21:** Children are not automatically shared between branches of the same tag.
- **R22:** Moving a branch preserves its identity, descendants, and assignments. A branch cannot be moved into itself or one of its descendants.
- **R23:** A branch can be deleted only if it has no children and no assignments. Recursive deletion is not automatic.
- **R24:** Adding a branch creates an empty branch without copying anything. Moving a branch where the same tag already exists requires an explicit conflict resolution.

## Tagging (R25–R32)

A **tagging** links an object to a branch. Assignments preserve branch context: assigning an object to `Work → Ferrari` is distinct from assigning it to `Interests → Ferrari`. Assigning an object to multiple branches does not create copies of it.

- **R25:** The pair `(object_id, branch_id)` is unique.
- **R26:** No assignment exists without a branch.
- **R27:** An object can have multiple taggings assigned to different branches.
- **R28:** When an object's last tagging is removed, the object is assigned to `Untagged`. When an ordinary branch is assigned to an object assigned only to `Untagged`, the `Untagged` assignment is removed automatically.
- **R29:** A transfer requires an existing source assignment. An object cannot be transferred from a context where it is not assigned.
- **R30:** A nonexistent destination or object results in an error.
- **R31:** Operations with no effect do not create new assignments.
- **R32:** Contexts are not synchronized automatically. A suggestion does not become an assignment without explicit confirmation.

## Attribute Namespaces (R33–R36)

An **attribute** describes a structured property of an object, independently of its branch assignments. An attribute has a key and may belong to a namespace. Namespaces group properties by context and distinguish properties with the same key but different meanings. For example, `photo.year` and `invoice.year` describe years in different contexts; `color` is an example without a namespace. A namespace is independent of any tag with a similar name.

- **R33:** Namespace names are unique and case-insensitive.
- **R34:** A namespace can exist without definitions as an empty template. It is assigned to an object as a whole, not as individual definitions. Applicable values default to `NULL` and may be supplied later.
- **R35:** Deleting a namespace deletes its object assignments, all its definitions, and their values on objects.
- **R36:** Renaming a namespace does not break its values on objects.

## Attribute Definitions (R37–R41)

Attribute definitions belong to the metadata schema. The primitive types are `TEXT`, `NUMBER`, `DATE`, and `BOOLEAN`. The schema distinguishes unassigned values from present values such as `0`, an empty string, or an empty list.

- **R37:** Each key can appear at most once within a namespace, or once among definitions without a namespace. Key comparison is case-insensitive.
- **R38:** An `ENUM` definition requires an explicit primitive value type (`TEXT`, `NUMBER`, `DATE`, or `BOOLEAN`) and a non-empty list of allowed values. Every value must match the declared type; mixed types are not allowed. Allowed values must be unique, including under case-insensitive comparison for text. Dates use `YYYY-MM-DD` strings.
- **R39:** Primitive definitions (`TEXT`, `NUMBER`, `DATE`, and `BOOLEAN`) do not have an enum value type or allowed values. A `LIST` definition declares one element type from those primitives and does not have an enum value type or allowed values. Lists of `ENUM` or `LIST`, including nested lists, are not supported.
- **R40:** Deleting a definition deletes its values on objects.
- **R41:** Changing a definition's type must leave all affected values consistent with the new type. The user controls the conversion; an impact preview shows the proposed changes before they are applied. The conversion procedure and handling of values that cannot be converted remain to be defined.

## Object Attributes (R42–R49)

- **R42:** Attributes can be namespaced, grouped in a reusable template, or free, without a namespace. Both have definitions in the controlled vocabulary.
- **R43:** Every attribute definition must exist before assignment. A namespace must exist before an attribute is defined within it and must be assigned to the object as a whole before any of its values can be set.
- **R44:** An attribute's type is specified in its definition, not inferred when a value is first assigned. Creating an object or assigning a value does not create a definition or namespace.
- **R45:** An object has at most one stored value per attribute definition, whether namespaced or free. A `LIST` value contains zero or more elements; other types hold a single value.
- **R46:** An applicable attribute defaults to `NULL` when no value is assigned; `NULL` may also be assigned explicitly. Unsetting a value restores `NULL`. Non-`NULL` values are validated against their definition's type when assigned.
- **R47:** A non-`NULL` `ENUM` value must match the declared primitive type and be one of the allowed values. `NULL` is permitted independently of that list. A number and a string containing the same digits are distinct. A `LIST` may be empty and preserves element order. Its values must be unique, including under case-insensitive comparison for text. Its elements cannot be `NULL`; an empty list is distinct from a `NULL` attribute.
- **R48:** Deleting an object deletes all its attributes.
- **R49:** Attributes are independent of tags and branches. They can be used in global queries or queries limited to a branch.

## Queries (R50–R60)

Tag searches use branch context and include descendant branches. A search for `tag:Ferrari` can match objects under any branch that references `Ferrari`; a search for `tag:Work.Ferrari` is limited to matching branches under `Work` and their descendants. Attribute filters can be combined with tag criteria, as in `(tag:Interests.Ferrari) AND (photo.year = 2026)`.

Attribute comparisons use values compatible with the attribute's type.

- **R50:** A query is read-only and does not pass through the transaction manager.
- **R51:** An invalid query produces an explicit error, never a partial result.
- **R52:** Each object appears only once in the results, even if it satisfies multiple conditions.
- **R53:** Tag name comparisons are case-insensitive.
- **R54:** `tag:*` matches all registered objects, including those assigned to `Untagged`.
- **R55:** Attribute key comparisons are case-insensitive. Text value comparisons are also case-insensitive.
- **R56:** The operators `>`, `<`, `>=`, and `<=` are allowed only for scalar `NUMBER` or `DATE` attributes. They produce an error for other types, including `LIST`. For a present `LIST`, `=` matches if any element equals the query value; `!=` matches if no element equals it. Query values must match the declared element type.
- **R57:** A condition on an attribute in a nonexistent namespace produces an error. A condition on a nonexistent free attribute returns zero results.
- **R58:** `= NULL` matches an applicable attribute without an assigned value. An object without the attribute's namespace assigned does not match.
- **R59:** `!= NULL` matches an applicable attribute with an assigned value.
- **R60:** A `!=` comparison against a non-`NULL` value matches applicable attributes whose value differs or is `NULL`. For example, `photo.year != 2025` includes objects with `photo.year = NULL` but excludes objects without the `photo` namespace assigned.

## Transactions and Validation (R61–R71)

- **R61:** No cycles are allowed between branches. A branch cannot be its own parent or the parent of one of its ancestors.
- **R62:** No cycles are allowed between tag identities. The global graph of parent-child tag relationships must be acyclic.
- **R63:** `A → B` and `B → A` cannot coexist, even in separate contexts.
- **R64:** Deleting a link does not delete other equivalent links. Automatically merging two branches with the same tag is forbidden. Merging two tags when the substitution would create a cycle is forbidden. A merge always requires an explicit choice.
- **R65:** The transaction manager validates modification operations and executes each plan, whether confirmed in Desktop or submitted through the CLI, as a single atomic transaction. Read operations do not pass through it.
- **R66:** If a business rule is violated or an error occurs, no part of the plan is applied.
- **R67:** Desktop provides a preview of structural changes, showing their impact and conflicts, before confirmation. CLI commands proceed without a preview or confirmation, subject to the same validation and transaction checks, except that reset asks for confirmation unless `--force` is supplied. Previews show values affected by cascading deletions and proposed attribute type conversions.
- **R68:** A preview does not modify data and does not count as confirmation.
- **R69:** On confirmation of a Desktop preview, the transaction manager rechecks references, constraints, and the state used for the preview. CLI operations check references and constraints before execution.
- **R70:** If data has changed since a Desktop preview, confirmation is rejected.
- **R71:** Concurrent operations cannot bypass constraints. Conflicts cannot be resolved automatically without an explicit user choice.

## Names (R72–R74)

- **R72:** Tag names, namespace names, and attribute keys must be non-empty and cannot contain `.`, `"`, `\`, `*`, or control characters, including tabs and line breaks. Spaces are allowed within a name, but not at its beginning or end. Invalid names are rejected rather than trimmed. Text comparisons are case-insensitive throughout the model: values that differ only in letter case are equal.
- **R73:** A dot separates path components and cannot be part of an individual name. Paths with empty components are invalid. An attribute reference contains either a key or a namespace and a key.
- **R74:** The restrictions on tag names, namespace names, and attribute keys do not apply to object names, file paths, descriptions, or attribute values.
