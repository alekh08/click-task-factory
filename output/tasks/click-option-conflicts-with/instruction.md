# Declare mutually exclusive options with `conflicts_with`

**Motivation**

"Option X can't be used with option Y" is one of the most common Click feature requests. Today every command has to check this by hand in its callback, and the error messages differ from command to command. This feature adds a declarative `conflicts_with` parameter to `click.Option`. Click then reports a consistent usage error before the command runs.

## Requirements

**API**

- `click.Option.__init__` gains a keyword parameter `conflicts_with: str | Sequence[str] | None = None`. `@click.option(...)` accepts it too.
- The names are parameter **names**, meaning the Python identifiers in `Parameter.name` such as `"fmt_csv"`. Option flags such as `"--csv"` are not accepted.
- The value is stored on `Option.conflicts_with` as a tuple, in the order given:
  - `None` becomes `()`.
  - A string `"x"` becomes `("x",)`.
  - A sequence becomes `tuple(seq)`.
- `click.Argument(...)` and `@click.argument(...)` reject `conflicts_with`. `@click.argument` rejects it at decoration time. Both raise `TypeError` with exactly this message:
  `'conflicts_with' is not supported for arguments. Declare the conflict on an option instead.`
- `Option.to_info_dict()` behaves as follows:
  - When at least one name is declared, it includes `"conflicts_with"` as a list of the names in the given order.
  - When none is declared, the key is omitted.

**Semantics**

- **Symmetric.** Two parameters conflict if either one lists the other's name. Targets may be options or arguments of the same command. Only options can declare conflicts.
- **When a parameter is provided.** A parameter counts as provided only when `ctx.get_parameter_source(name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`.
  - The environment value can come from `envvar` or from `auto_envvar_prefix`.
  - `DEFAULT`, `DEFAULT_MAP`, `PROMPT` and no source never trigger a conflict.
- **Flags and multiple options.**
  - A boolean flag counts as provided when either of its forms is given. `--no-color` counts the same as `--color`.
  - A `multiple=True` option given at least once is provided.
- **When the check runs.** It runs in `Command.parse_args`:
  - after all parameters have been processed, including conversion, callbacks, prompts and normalisation of unset values to `None`;
  - **before** the "unexpected extra arguments" check;
  - therefore before the command callback runs. For a group, it also runs before the group callback and any subcommand.
- **Eager options.** Eager options that exit during processing, such as `--help` and `--version`, exit first. They exit normally, with no conflict error and no validation error.
- **Resilient parsing.** When `ctx.resilient_parsing` is true, neither the validation nor the conflict check runs.
- **Conflict error.** A conflict raises `click.UsageError` (exit code 2) via `ctx.fail`, with exactly this message:
  `{A} cannot be used together with {B}.`
  - `A` and `B` are the parameters' `get_error_hint(ctx)` strings.
  - `A` is the parameter declared **earlier** in `Command.params`. This holds regardless of which side declared the conflict and the order the user typed them.
  - Examples:
    - `'-j' / '--json' cannot be used together with '-c' / '--csv'.`
    - `'--stdin' cannot be used together with '[SRC]'.`
- **Several conflicting pairs.** Only one pair is reported.
  - Pairs are ordered by the declaration position of their earlier parameter, then of their later parameter.
  - The first pair in that order where both parameters are provided is reported.
  - Example: options `a, b, c` are declared in that order. `a` has `conflicts_with=["c"]` and `b` has `conflicts_with=["a"]`. Giving all three reports `a` with `b`.
- **Shared names.** Parameters that share a name (feature switches) act as one parameter, represented by the first one declared.
  - That first parameter's position orders the pair.
  - Its error hint appears in the message, whichever switch was given and whichever switch declared the conflict.
  - Parameters without a name are ignored.
- **Developer errors.** At the same point in `parse_args`, every declared name is validated, even when nothing was provided (for example `make_context("cli", [])`). Validation raises `ValueError`, not `UsageError`. In these messages, `{hint}` is the declaring option's `get_error_hint(ctx)`:
  - When the name matches no parameter:
    `Option {hint} lists unknown parameter {name!r} in 'conflicts_with'.`
  - When the name is the option's own name:
    `Option {hint} cannot list its own name {name!r} in 'conflicts_with'.`
- **Unaffected cases.** Commands without declarations behave exactly as before. Options outside any declared conflict combine freely.

## Examples

```python
@click.command()
@click.option("--json", "fmt_json", is_flag=True, conflicts_with="fmt_csv")
@click.option("--csv", "fmt_csv", is_flag=True)
def cli(fmt_json, fmt_csv):
    click.echo(f"json={fmt_json} csv={fmt_csv}")
```

```
$ cli --csv --json
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: '--json' cannot be used together with '--csv'.
$ echo $?
2
$ cli --json
json=True csv=False
```

```python
@click.command()
@click.option("--json", "fmt", flag_value="json")
@click.option("--csv", "fmt", flag_value="csv")
@click.option("--plain", is_flag=True, conflicts_with="fmt")
def out(fmt, plain): ...
```

`out --csv --plain` fails with `Error: '--json' cannot be used together with '--plain'.`

## Notes

- Keep all existing behaviour backward compatible. This includes the `to_info_dict()` output of options that don't use the feature.
- Use and extend only the public API described above. Implement the work under `src/click/`, mainly in `src/click/core.py`.
- Tests are provided separately. Do not rely on adding them.
