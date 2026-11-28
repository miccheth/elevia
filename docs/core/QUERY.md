# QUERY

Explicit, read-only search. No TransactionManager, preview, or lock. A query
does not modify data or produce side effects.

The syntax supports two types of conditions: `tag:path` and
`namespace.key = value` (or `key = value` for free attributes). Conditions
can be combined using the logical operators `AND`, `OR`, and `NOT`.

## Syntax

```ebnf
query = or_expr ;

or_expr = and_expr , { "OR" , and_expr } ;
and_expr = term , { "AND" , term } ;
term = [ "NOT" ] , atom ;
atom = "(" , query , ")" | condition ;

condition = tag_condition | attr_condition ;

tag_condition = "tag:" , tag_value ;
tag_value = "*" | tag_path | '"' , tag_path , '"' ;
tag_path = component , { "." , component } ;

attr_condition = attr_path , operator , value ;
attr_path = attribute_name | '"' , attribute_name , '"' ;
attribute_name = component , [ "." , component ] ;
operator = "=" | "!=" | ">" | "<" | ">=" | "<=" ;

value = string | number | date | boolean ;

component = name_character , { name_character } ;
string = '"' , text , '"' ;
number = [ "-" ] , digit , { digit } , [ "." , digit , { digit } ] ;
date = '"' , YYYY-MM-DD , '"' ;
boolean = "true" | "false" ;
```

Tag names, namespace names, and attribute keys cannot contain `.`, `"`, `\`,
or `*`; each component must be non-empty. A dot always separates components,
including inside quotes. Quote the entire path when a component contains
spaces or other query syntax characters. Unquoted paths are limited to
components made of letters, digits, and underscores. Quoting components
separately, as in `"Work"."Ferrari"`, is invalid. `tag:*` is the only
wildcard; `tag:"*"` is not a tag name. An attribute path contains at most a
namespace and a key. For the model rules, see [Business Rules](BUSINESS_RULES.md#tag-and-attribute-names).

For example, `tag:"Mario Senior.Ufficio"` identifies the consecutive names
`Mario Senior` and `Ufficio`, and `"photo.year" = 2025` refers to `year` in
the `photo` namespace. `tag:"Work..Ferrari"`, `tag:".Work"`,
`tag:"Work."`, and `"a.b.c" = 1` are invalid. These naming restrictions do
not constrain text values or file paths.

## Attribute Value Types

Query conditions use the attribute's `value_type` to interpret and validate
the supplied value.

| Attribute type | Query value | Example |
| --- | --- | --- |
| `TEXT` | Quoted string | `title = "Report"` |
| `NUMBER` | Integer or decimal number | `photo.year = 2025` |
| `DATE` | Quoted date in `YYYY-MM-DD` format | `work.deadline < "2025-12-31"` |
| `BOOLEAN` | `true` or `false` | `published = true` |
| `ENUM` | A value matching its declared primitive type and a value in `allowed_values` | `work.status = "approved"` or `rating = 1` |
| `LIST` | A scalar matching its declared element type | `authors = "Mario"` |

An enum declares one primitive type: `TEXT`, `NUMBER`, `DATE`, or `BOOLEAN`.
All its values use that type. Text and dates are quoted, numbers are unquoted,
and Boolean values are `true` or `false`. A numeric enum value is not
interchangeable with a quoted string containing the same digits.
Enum comparisons support `=` and `!=`, not ordering operators.

For a present list, `=` matches when at least one element equals the query
value; `!=` matches when none do. Thus an empty list matches `!=` but not `=`.
The value must match the list's declared element type. Ordering operators are
not supported for lists, even when their elements are numbers or dates.
Missing list attributes follow the same missing-value semantics as other
attributes; an empty list is not missing. Conditions on the same list are
evaluated independently and may match different elements.

The attribute type distinguishes a date from a text value: both are
written in quotes. A value incompatible with the attribute type produces
an explicit error.

The operators `>` , `<`, `>=`, and `<=` are allowed only for `NUMBER`
and `DATE` scalar attributes. Equality and inequality use `=` and `!=`.

## Style

Write a single condition without parentheses. When combining conditions,
the examples below place each condition in parentheses, with the operator
between them. Parentheses are optional where the grammar does not require
them.

```text
tag:Ferrari
tag:*
tag:Passioni.Ferrari.Fotografie
photo.year = 2025
work.status = "approved"
colore = "rosso"

(tag:Ferrari) AND (tag:Fotografie)
(tag:Ferrari) OR (tag:Passioni)
NOT (tag:Fotografie)
(tag:Ferrari) AND NOT (tag:Fotografie)
((tag:Ferrari) OR (tag:Passioni)) AND (tag:Contratti)
(tag:Ferrari) AND (photo.year = 2025)
(photo.year >= 2020) AND (photo.year <= 2025)
(tag:Contratti) AND (work.status = "approved")
```

## Semantics

`tag:X.Y.Z` matches Objects with a Tagging on a Branch whose path contains
the Tags `X`, `Y`, and `Z` consecutively. The path may continue beyond `Z`,
so Objects assigned to descendant Branches also match.

| Condition | Returns |
| --- | --- |
| `tag:*` | All registered Objects, including those in `Untagged` |
| `tag:Ferrari` | Objects assigned to Ferrari in any branch, including descendants |
| `tag:Ferrari.Fotografie` | Objects in the Ferrari → Fotografie branch under any root |
| `tag:Passioni.Ferrari.Fotografie` | Objects in the same branch, but only under Passioni |
| `tag:Lavoro.Ferrari.Contratti` | Objects in the work contracts branch |

Attribute conditions such as `namespace.key = value` or `key = value` for
free attributes match Objects that have the specified attribute and value.
The operators `>`, `<`, `>=`, and `<=` are allowed only for attributes of
type `NUMBER` or `DATE`.

| Condition | Returns |
| --- | --- |
| `photo.year = 2025` | Objects with `photo.year` equal to 2025 |
| `work.status = "approved"` | Objects with `work.status` equal to "approved" |
| `finance.amount >= 1000` | Objects with `finance.amount` greater than or equal to 1000 |
| `work.deadline < "2025-12-31"` | Objects with `work.deadline` before December 31, 2025 |
| `colore = "rosso"` | Objects with the free attribute `colore` equal to "rosso" |
| `anno = 2025` | Objects with the free attribute `anno` equal to 2025 |

Using the data from the README:

```text
tag:Ferrari → obj-001, obj-002, obj-003
tag:Ferrari.Contratti → obj-001, obj-002
tag:Lavoro.Ferrari.Contratti → obj-001
(tag:Ferrari) AND (tag:Contratti) → obj-001, obj-002
(tag:Ferrari) AND NOT (tag:Fotografie) → obj-001, obj-002
(tag:Passioni.Ferrari) AND NOT (tag:Contratti) → obj-003
photo.year = 2025 → obj-003 (if obj-003 has photo.year = 2025)
(tag:Ferrari) AND (photo.year = 2025) → obj-003
```
