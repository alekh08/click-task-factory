# Validation evidence: click-task-factory

- Repository: `pallets/click` at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (tag `8.5.1`)
- Baseline at base commit (pinned Docker image): 2434 passed, 24 skipped, 31000 deselected, 1 xfailed in 20.18s
- Report generated: 2026-12-06T11:38:33

## Validation matrix

| Task | Category | F2P | P2P | Mutants killed | Repairs | nop | oracle | Harbor | lint |
|---|---|---:|---:|---:|---:|---:|---:|---|---|
| `click-byte-size-param-type` | param-types | 110 | 2434 | 13/16 | 0 | 0.0 | 1.0 | PASS | clean |
| `click-completion-matching-modes` | shell-completion | 49 | 2434 | 10/16 | 0 | 0.0 | 1.0 | PASS | clean |
| `click-option-conflicts-with` | option-semantics | 34 | 2434 | 14/16 | 2 | 0.0 | 1.0 | PASS | clean |
| `click-option-help-sections` | help-formatting | 20 | 2434 | 13/16 | 1 | 0.0 | 1.0 | PASS | clean |
| `click-usage-error-exit-code` | errors-exit | 82 | 2434 | 13/16 | 0 | 0.0 | 1.0 | PASS | clean |

Expected: nop = 0.0 (feature tests fail, regressions pass), oracle = 1.0.

## Tasks

### click-byte-size-param-type: Add a ByteSize parameter type for human-readable sizes

*param-types*. Adds `click.ByteSize`, a parameter type that turns values like `10MB`, `1.5GiB` or `512` into an integer number of bytes, with optional inclusive bounds. CLIs that take cache sizes, upload limits or buffer sizes currently have to write their own parser and error messages.

Rules: A string value is stripped of leading and trailing whitespace and must match `<number><optional whitespace><optional unit>`. `<number>` is a non-negative decimal written only with digits and at most one '.', with at least one digit, e.g. `10`, `1.5`, `.5`. Signs, exponents (`1e3`) and underscores are rejected.; Units are matched case-insensitively. `B` or no unit means bytes. `KB, MB, GB, TB, PB` are powers of 1000. `KIB, MIB, GIB, TIB, PIB` are powers of 1024. The single letters `K, M, G, T, P` use `short_unit_base`, which defaults to 1000; with `short_unit_base=1024` they are binary.; Arithmetic is exact (decimal, not float). If number times multiplier is not a whole number of bytes, conversion fails with `{value!r} is not a whole number of bytes.`, e.g. `'0.5B'` or `'1.0001KB'`. Otherwise the result is a Python `int`.; Any other unparsable string fails with `{value!r} is not a valid byte size.`, e.g. `'-1KB'`, `'10XB'`, `''`, `'1e3'`.; A non-bool `int` value, such as one from `default=`, is returned unchanged after the bounds check. Values of any other non-string type, including `bool` and `float`, fail with the 'not a valid byte size' message.; `min` and `max` are inclusive bounds in bytes, and each may be None. Violations fail with `{value!r} is smaller than the minimum of {min} bytes.` or `{value!r} is larger than the maximum of {max} bytes.`, where `{value!r}` is the original input value.

Surviving mutants (possibly equivalent): `src/click/types.py:960: `raise ValueError("'short_unit_base' must be 1000 or 1024.")` -> `raise ValueError("'short_unit_base' must be 1000 and 1024.")``; `src/click/types.py:932: `letters ``K``, ``M``, ``G``, ``T`` and ``P`` are powers of` -> `letters ``K``, ``M``, ``G``, ``T`` or ``P`` are powers of``; `src/click/types.py:966: `raise ValueError("'max' must not be negative.")` -> `raise ValueError("'max' must be negative.")``

Build history: ok

### click-completion-matching-modes: Configurable matching for shell completion candidates

*shell-completion*. Adds a `completion_matching` context setting that controls how built-in completion filters candidates: by prefix (current behaviour), by substring, or by subsequence. Users with many subcommands or choices can type `cfg` to find `config` or `show-config`.

Rules: `Context` accepts `completion_matching: str | None = None`, also through `context_settings`. None means inherit from the parent, and the root default is `'prefix'`. Allowed values are `'prefix'`, `'substring'` and `'subsequence'`.; Any other value raises ValueError when the Context is created, with the message `completion_matching must be one of 'prefix', 'substring', 'subsequence', got {value!r}.`; `'prefix'` keeps the current behaviour. `'substring'` matches when the incomplete text appears anywhere in the candidate. `'subsequence'` matches when the characters of the incomplete text appear in the candidate in order, not necessarily contiguously.; The setting applies to subcommand names in `Group.shell_complete`, to option names in `Command.shell_complete`, and to `Choice.shell_complete`. Option strings are compared including their dashes, so `-col` matches `--color` under 'substring'.; `Choice` keeps its `case_sensitive` behaviour in every mode. Command and option names are always compared case-sensitively.; Matching candidates are returned in the same relative order as under 'prefix' mode. Candidates are never reordered by match quality.

Surviving mutants (possibly equivalent): `src/click/shell_completion.py:647: `:raises ValueError: If ``mode`` is not a known strategy.` -> `:raises ValueError: If ``mode`` is a known strategy.``; `src/click/shell_completion.py:647: `:raises ValueError: If ``mode`` is not a known strategy.` -> `:raises ValueError: If ``mode`` is a known strategy.``; `src/click/core.py:78: `:attr:`Context.completion_matching` and keeps the order of` -> `:attr:`Context.completion_matching` or keeps the order of``; `src/click/core.py:301: ```"substring"``, or ``"subsequence"``. If not set, it is inherited` -> ```"substring"``, and ``"subsequence"``. If not set, it is inherited``; `src/click/core.py:301: ```"substring"``, or ``"subsequence"``. If not set, it is inherited` -> ```"substring"``, or ``"subsequence"``. If set, it is inherited``

Build history: ok

### click-option-conflicts-with: Declare mutually exclusive options with conflicts_with

*option-semantics*. Adds `conflicts_with` to `Option`, so an option can declare that it must not be used together with other named parameters. Click reports a clear usage error instead of each command implementing the check by hand, which is one of the most common Click feature requests.

Rules: `conflicts_with` accepts a single parameter name (str) or a sequence of names. Names are parameter `name`s (Python identifiers), not option flags. The value is stored as a tuple on `Option.conflicts_with`, defaulting to `()`.; A conflict is symmetric: declaring it on either side is enough. Targets may be Options or Arguments.; A parameter counts as 'provided' only if its ParameterSource is COMMANDLINE or ENVIRONMENT. DEFAULT, DEFAULT_MAP and PROMPT never trigger a conflict.; The check runs in `Command.parse_args` after all parameters are processed and before the callback is invoked. Eager options such as `--help` and `--version` still exit first, without error.; On conflict, a `UsageError` is raised with exit code 2 and the message `{A} cannot be used together with {B}.` A and B are the `get_error_hint(ctx)` strings of the two parameters, and A is the one declared earlier on the command, e.g. `'--json' cannot be used together with '--csv'.` If several pairs conflict, only the first pair in declaration order is reported.; Flags count when given in either form: `--no-color` is 'provided' just like `--color`. A `multiple=True` option given at least once is provided.

Surviving mutants (possibly equivalent): `src/click/core.py:2997: `:param conflicts_with: Name or names of other parameters of the same` -> `:param conflicts_with: Name and names of other parameters of the same``; `src/click/core.py:2999: `parameter names, not option flags.` -> `parameter names, option flags.``

Build history: regression → ok → ok

### click-option-help-sections: Group options under custom help sections

*help-formatting*. Adds `help_section` to `Option`, so related options appear under their own heading in `--help`, e.g. a `Network` section next to the default `Options` section. Long-lived issues ask for option groups in help output without extra libraries.

Rules: `help_section` defaults to None. A value that is not a str raises TypeError at construction, and an empty string raises ValueError. The value is stored as `Option.help_section`.; Options with no `help_section` render in the default `Options` section exactly as before. The automatic help option always renders there.; Each distinct `help_section` value gets its own section whose heading is that exact string, followed by ':' as for other headings. Names are case-sensitive.; Custom sections render immediately after the default `Options` section, ordered by the first declared visible option of each section. Within a section, options keep declaration order.; Hidden options are ignored. A section whose options are all hidden is not rendered. If there are no unsectioned visible options and no help option, the `Options` heading is omitted.; Each section's definition list is laid out independently, as a separate `write_dl` call.

Surviving mutants (possibly equivalent): `revert hunk #6 of src/click/core.py (line 3262)`; `revert hunk #2 of src/click/core.py (line 2961)`; `src/click/core.py:1303: `independently. Hidden options are ignored and empty sections are not` -> `independently. Hidden options are ignored or empty sections are not``

Build history: regression → ok

### click-usage-error-exit-code: Make the usage-error exit code configurable

*errors-exit*. Adds a `usage_error_exit_code` context setting and a per-exception `exit_code` keyword on `ClickException`. Tools that must follow a project's own exit-code conventions can change the hard-coded `2` for usage errors or set codes on individual errors.

Rules: `Context` accepts `usage_error_exit_code: int | None = None`, also through `context_settings`. When it is None, a child context inherits the parent's value.; When a `UsageError` or any subclass (BadParameter, MissingParameter, NoSuchOption, NoSuchCommand, BadOptionUsage, BadArgumentUsage, NoArgsIsHelpError) has a `ctx`, its `exit_code` resolves to `ctx.usage_error_exit_code` if that is not None, otherwise 2. A UsageError without a ctx uses 2.; `ClickException.__init__` and every subclass constructor accept a keyword-only `exit_code: int | None = None`. An explicit instance value overrides both the class default and the context setting.; Validation applies to both `usage_error_exit_code` and `exit_code`: a value that is not an `int` in the range 0..255, or that is a `bool`, raises ValueError at Context or exception construction.; In standalone mode, the process exits with the resolved `exit_code`, which shows as `Result.exit_code` under CliRunner. In non-standalone mode, the exception propagates and its `exit_code` attribute reports the resolved value.; Errors raised through `ctx.fail()` inside a callback use that context's setting.

Surviving mutants (possibly equivalent): `src/click/exceptions.py:41: `0 to 255, or if it is a :class:`bool`.` -> `0 to 255, and if it is a :class:`bool`.``; `src/click/core.py:285: `(:exc:`UsageError` and its subclasses) raised with this context.` -> `(:exc:`UsageError` or its subclasses) raised with this context.``; `src/click/exceptions.py:59: `:attr:`Context.usage_error_exit_code`. Must be an ``int`` from 0 to` -> `:attr:`Context.usage_error_exit_code`. Must be an ``int`` from 1 to``

Build history: ok

## Diversity (token Jaccard similarity between feature specs)

| | byte-size-param-type | completion-matching-modes | option-conflicts-with | option-help-sections | usage-error-exit-code |
|---|---:|---:|---:|---:|---:|
| byte-size-param-type | 1.00 | 0.11 | 0.15 | 0.09 | 0.12 |
| completion-matching-modes | 0.11 | 1.00 | 0.13 | 0.14 | 0.12 |
| option-conflicts-with | 0.15 | 0.13 | 1.00 | 0.16 | 0.12 |
| option-help-sections | 0.09 | 0.14 | 0.16 | 1.00 | 0.08 |
| usage-error-exit-code | 0.12 | 0.12 | 0.12 | 0.08 | 1.00 |

## Ideation round 0: 12 candidates

- rejected `delimited-list-type`: not needed (quota filled) or category already covered
- rejected `option-occurrence-limits`: not needed (quota filled) or category already covered
- rejected `runner-invocation-records`: not needed (quota filled) or category already covered
- rejected `strict-default-map`: not needed (quota filled) or category already covered
- rejected `command-aliases`: not needed (quota filled) or category already covered
- rejected `options-from-dataclass`: not needed (quota filled) or category already covered
- rejected `format-table-helper`: not needed (quota filled) or category already covered

## Model usage (all recorded calls)

- Calls: 19; models: {'claude-opus-5-5': 19}
- Model time: 3475 s; reported cost: $8.72
