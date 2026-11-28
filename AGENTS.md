# Project Rules

- Read `README.md` first to understand the project and its current scope.
- Never read the contents of `_private/`.
- Respond to the user in the language they use, unless asked otherwise.
- Write code identifiers, comments, docstrings, documentation, and commit
  messages in English.


# Documentation Changes

- When creating a documentation file, add a link and a brief description to
  the Documentation section of `README.md`.
- Do not describe proposed behavior as already implemented.

## Markdown Formatting

- Use one space between heading markers and heading text.
- Place two empty lines before each level-one heading (`#`), except at the
  beginning of a file.
- Place one empty line before headings of level two or deeper.
- Place one empty line after every heading.
- Do not skip heading levels: a `###` heading must follow a `##` section.
- Follow the existing file's capitalization style for headings.
- Separate paragraphs with one empty line.
- Leave one empty line before and after lists, tables, and fenced code blocks.
- Use `-` for unordered lists and `1.`, `2.`, etc. for ordered lists.
- Indent nested list items consistently within the same list.
- Use tables when comparing items across shared fields; keep column spacing
  consistent within each table.
- Use fenced code blocks with a language identifier. Use `text` for plain text,
  syntax descriptions, and diagrams.
- Use inline code for commands, file paths, identifiers, and literal values.
- Use relative links for references to other files in the repository.
- Use bold for important concepts, rules, and distinctions, without
  highlighting every term.
- Do not add spaces at the end of lines. End each file with a newline.


# Code Changes

- Read the relevant specifications before implementing behavior.
- Inspect existing code and tests before editing.
- Add or update tests for changed behavior.
- If specifications conflict, report the conflict and ask for a decision
  before implementing the affected behavior.


# Guides and Resources

| File                                                         | Contents                                                            | When to use it                                    |
| ------------------------------------------------------------ | ------------------------------------------------------------------- | ------------------------------------------------- |
| [.agent/reference/ai-slop.md](.agent/reference/ai-slop.md)   | Complete guide: common signs, principles, and sources               | To understand what AI slop is and why to avoid it |
| [.agent/rules/anti-slop.md](.agent/rules/anti-slop.md)       | 10 practical rules (no preambles, simple words, no em dashes, etc.) | Before and while writing any prose                |
| [.agent/rules/ai-slop-eval.md](.agent/rules/ai-slop-eval.md) | Review checklist (27 checks)                                        | After thinking, before making a change            |
