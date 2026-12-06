"""Prompt templates for every LLM stage of the factory."""

from __future__ import annotations

SYSTEM = """\
You are a senior maintainer of Click, the Python command-line interface toolkit \
(pallets/click). You design realistic, well-scoped feature work for the project \
and implement it with production-quality code and rigorous pytest tests. \
You follow the requested output format exactly, because your output is parsed by a program."""

# Feature taxonomy: each generated task must come from a different category so
# that tasks differ in behaviour, rules and interactions, not just wording.
TAXONOMY = {
    "param-types": "Parameter types & value conversion (click/types.py): new ParamType behaviour, conversion rules, validation messages.",
    "option-semantics": "Option/argument declaration semantics (click/core.py Parameter/Option/Argument): new declaration flags, counting, constraints between values.",
    "help-formatting": "Help, usage and documentation rendering (click/formatting.py, help generation in core.py).",
    "errors-exit": "Error reporting and exit behaviour (click/exceptions.py, error formatting, exit codes).",
    "shell-completion": "Shell completion (click/shell_completion.py): completion items, sources, filtering rules.",
    "testing-utils": "Testing utilities (click/testing.py CliRunner/Result): new inspection or invocation capabilities.",
    "context-defaults": "Context, default resolution and environment variables (Context, default_map, auto_envvar_prefix, ParameterSource).",
    "groups-dispatch": "Command groups, chaining, command lookup and dispatch (Group, command resolution, aliases).",
    "decorators": "Decorators and composition helpers (click/decorators.py): new decorators or decorator options.",
    "termui-pure": "Deterministic terminal utilities (click/termui.py, click/utils.py) that can be tested without a TTY: styling, text helpers, formatting of values.",
}

IDEATE = """\
# Goal
Propose {num_candidates} candidate FEATURE-DEVELOPMENT tasks for the Click codebase \
at release {base_ref} (commit {base_commit}). Each will become a benchmark task: an AI coding \
system receives only a written requirement and must implement it; hidden tests then grade it.

# Hard requirements for every candidate
- It is a NEW feature or a deliberate CHANGE to existing behaviour. Bug fixes are out of scope.
- It does NOT already exist in Click (at this commit or on upstream main). Name every new public \
identifier it introduces (parameter names, functions, classes, attributes) in `new_identifiers` \
so we can verify novelty mechanically. Prefer distinctive names.
- Realistic: something Click users plausibly ask for in issues (validation helpers, better help \
output, richer completion, testing conveniences, configuration resolution, etc.).
- Implementable by an expert in roughly 40-250 changed lines inside `src/click/`, with no new \
dependencies, no network, no OS-specific or interactive-TTY behaviour (no pagers, editors, getchar, \
real terminals, signals, threads, timing).
- Fully testable, deterministically, through Click's public API (e.g. `CliRunner`).
- Backward compatible: existing behaviour that is not explicitly changed must keep working.
- Has several precise, checkable rules (edge cases, error messages, interactions with existing \
features) so that it can be specified unambiguously and graded with many tests.
- Not trivially small (not just one new keyword that is stored and returned).

# Diversity
Spread the candidates across these categories; no two candidates in the same category if you can \
avoid it, and never two candidates that change the same behaviour:
{taxonomy}

# Already generated (do NOT propose these or close variants)
{existing}

# Click public API at this commit (signatures and first docstring line)
{api_map}

# Recent changelog (for context about what already exists)
{changes}

# Output
Return ONLY a JSON array inside a ```json fenced block. Each element:
{{
  "id": "kebab-case-slug (2-5 words)",
  "title": "short imperative title",
  "category": "one of: {categories}",
  "summary": "2-3 sentences: what users get and why they want it",
  "behaviour_rules": ["precise rule 1", "precise rule 2", "... (5-10 rules incl. edge cases and errors)"],
  "public_api": ["signature or usage snippet of each new/changed public API"],
  "files": ["src/click/<file>.py", "... files the implementation will touch"],
  "new_identifiers": ["identifiers that must not already exist"],
  "difficulty": "medium | hard"
}}
"""

IMPLEMENT = """\
# Task
Implement this feature in Click (release {base_ref}) and write its hidden test suite.

## Feature
{feature_json}

# What to produce
1. SPEC: a precise behavioural specification of the feature as you implement it: public API \
(exact names, parameters, defaults), every rule, edge cases, exact error/warning messages \
and exception types, interaction with existing features. Everything the tests check MUST be \
stated here. It is later turned into the requirement document given to the coding system.
2. SOLUTION: the reference implementation as SEARCH/REPLACE edits to files under `src/click/` \
only. Production quality: type hints, docstrings, consistent with surrounding code style. \
Keep existing behaviour backward compatible unless the feature explicitly changes it. \
Do not edit tests, docs or CHANGES.md.
3. TESTS: one new pytest module `{test_path}` with {min_tests}-{max_tests} focused test \
functions (parametrize where natural) that:
   - test only behaviour stated in the SPEC, through Click's public API (use the `runner` \
fixture from tests/conftest.py, i.e. `click.testing.CliRunner`);
   - ALL fail on the unmodified codebase (import new names lazily inside tests, or reference \
new parameters, so that each test fails individually rather than the module failing to import);
   - all pass with your SOLUTION;
   - would detect plausible wrong implementations (off-by-one, wrong precedence, missing \
validation, wrong message);
   - are deterministic: no network, no sleeps, no real terminals; files only under `tmp_path`.
   Do not test private helpers or exact help-text layout beyond what the SPEC fixes.

# Edit format (parsed by a program; follow exactly)
SEARCH must match the current file content EXACTLY (including indentation) and be unique in \
the file; keep SEARCH blocks short but unambiguous (3-10 lines). Use several blocks for several \
changes. Example:

### FILE: src/click/types.py
<<<<<<< SEARCH
exact existing lines
=======
replacement lines
>>>>>>> REPLACE

For the new test module write the whole file:

### NEW FILE: {test_path}
<<<<<<< CONTENT
...entire file...
>>>>>>> END

# Response layout
## SPEC
...markdown...
## SOLUTION
...edit blocks...
## TESTS
...the NEW FILE block...

# Source files (current content)
{files}

# tests/conftest.py
```python
{conftest}
```

# Example of the existing test style (tests/{example_name}, excerpt)
```python
{example}
```
"""

REPAIR = """\
# Task
You are iterating on a generated feature task for Click. Validation failed. Fix the reference \
implementation and/or the hidden tests so that ALL requirements hold:
- every test in `{test_path}` FAILS on the unmodified codebase;
- every test in `{test_path}` PASSES with the solution;
- no existing Click test breaks;
- tests only check behaviour stated in the SPEC (update the SPEC if you change behaviour);
- tests detect plausible wrong implementations.

## Feature
{feature_json}

## Current SPEC
{spec}

## Validation failure ({stage})
{failure}

# Output
Reply with up to three sections (omit those you do not change):
## SPEC          (full replacement spec, only if it changes)
## SOLUTION      (SEARCH/REPLACE edits against the CURRENT files below)
## TESTS         (### NEW FILE: {test_path} block with the ENTIRE corrected test module)

Edit format:
### FILE: src/click/<file>.py
<<<<<<< SEARCH
exact current lines
=======
replacement
>>>>>>> REPLACE

### NEW FILE: {test_path}
<<<<<<< CONTENT
...
>>>>>>> END

# Current solution diff (against the base commit)
```diff
{diff}
```

# Current test module
```python
{tests}
```

# Current content of the touched source files
{files}
"""

INSTRUCTION = """\
# Task
Write `instruction.md`: the requirement document handed to an AI coding system that must \
implement this feature in the Click repository checked out at /app (release {base_ref}). It is \
the ONLY information the coding system receives, and hidden tests will grade its work.

Write it like a well-specified GitHub feature request from a maintainer:
- `# <Title>` then a short **Motivation** paragraph (why users need it).
- **Requirements**: precise bullet list covering EVERY behaviour the hidden tests check: exact \
public names, signatures, parameter names and defaults, return values, precedence rules, edge \
cases, exact error message text and exception types where tests assert them.
- **Examples**: one or two short usage examples with expected output.
- **Notes**: keep existing behaviour backward compatible; public API only; work happens under \
`src/click/` (tests are provided separately, do not rely on adding them).
Do NOT reveal test code, test names, the existence of specific test cases, or implementation \
details beyond the public contract. No hedging, no TODOs. Be complete and unambiguous, yet concise \
(roughly 250-700 words).

## Feature
{feature_json}

## Specification
{spec}

## Reference implementation (for your understanding only; do not copy it into the document)
```diff
{diff}
```

## Hidden tests (for your understanding only; every behaviour asserted here must be specified)
```python
{tests}
```

Reply with ONLY the markdown document.
"""

REVIEW = """\
# Task
You audit a benchmark task for requirement clarity. A coding system will receive ONLY the \
instruction below and must pass the hidden tests. Find every behaviour the tests assert that a \
careful engineer could NOT derive from the instruction alone (missing names, defaults, exact \
messages, precedence, edge cases, types), and anything in the instruction that contradicts the \
tests. Ignore purely stylistic issues.

## instruction.md
{instruction}

## Hidden tests
```python
{tests}
```

# Output
Return ONLY a JSON object in a ```json fenced block:
{{"verdict": "pass" | "revise",
  "gaps": ["each underspecified or contradictory point"],
  "revised_instruction": "full corrected markdown document if verdict is revise, else empty string"}}
"""
