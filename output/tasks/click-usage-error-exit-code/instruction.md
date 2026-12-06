# Make the usage-error exit code configurable

**Motivation**

Click exits with status `2` for every usage error, and that value is hard-coded. Some tools must follow their own exit-code conventions, such as `EX_USAGE` (64) from `sysexits.h`. These tools cannot change that code for all usage errors, and they cannot set a code on one error they raise themselves. This feature adds a context setting and a per-exception keyword so both cases are possible. Exit codes stay the same when neither is used.

## Requirements

**Context setting**

- `click.Context.__init__` gains a new last parameter, `usage_error_exit_code: int | None = None`.
- The value is stored as the public attribute `Context.usage_error_exit_code`.
- It can be set in any of these ways:
  - through `context_settings`, e.g. `@click.command(context_settings={"usage_error_exit_code": 64})`
  - as an extra keyword to `Command.make_context(...)`
  - as an extra keyword to `main(...)`
- Inheritance:
  - When the value is `None`, the context takes its parent's value.
  - A root context with no value has `None`.
  - An explicit value on a child overrides the parent's value for that child and its descendants. This includes `0`.
- `Context.to_info_dict()` is unchanged.

**Exception keyword**

- `ClickException` and every subclass accept a keyword-only `exit_code: int | None = None` after their existing parameters:
  - `ClickException(message, *, exit_code=None)`
  - `UsageError(message, ctx=None, *, exit_code=None)`. `BadArgumentUsage` uses this same constructor.
  - `BadParameter(message, ctx=None, param=None, param_hint=None, *, exit_code=None)`
  - `MissingParameter(message=None, ctx=None, param=None, param_hint=None, param_type=None, *, exit_code=None)`
  - `NoSuchOption(option_name, message=None, possibilities=None, ctx=None, *, exit_code=None)`
  - `NoSuchCommand(command_name, message=None, possibilities=None, ctx=None, *, exit_code=None)`
  - `BadOptionUsage(option_name, message, ctx=None, *, exit_code=None)`
  - `click.exceptions.NoArgsIsHelpError(ctx, *, exit_code=None)`
  - `FileError(filename, hint=None, *, exit_code=None)`
- Passing `exit_code` positionally raises `TypeError`. For example, `ClickException("m", 3)` and `UsageError("m", None, 3)` both raise it.
- Class-level defaults are unchanged: `ClickException.exit_code == 1` and `UsageError.exit_code == 2`.

**Resolution of `exc.exit_code`**, in order of precedence:

1. **Explicit value.** An `exit_code` passed to the constructor that is not `None` always wins. It overrides both the class default and any context setting. For example, `UsageError("m", ctx=ctx64, exit_code=2).exit_code == 2`.
2. **Context setting.** For `UsageError` and all its subclasses, the attached `ctx.usage_error_exit_code` is used if it is not `None`.
3. **Class default.** Otherwise the class's `exit_code` attribute is used:
   - `2` for built-in usage errors.
   - `1` for `ClickException` and `FileError`.
   - A user subclass's own class `exit_code`, for example `3`. The context setting still overrides this value.

Further resolution rules:

- A `UsageError` with no ctx uses its class default.
- Assigning `exc.ctx = ...` re-resolves `exit_code`:
  - Attaching a context that has a setting applies that setting.
  - Attaching a context whose setting is `None` restores the class default.
  - An explicit `exit_code` is never changed by either case.
- Click attaches the context automatically to usage errors raised without one, for example from parameter callbacks or command callbacks. Those errors therefore follow the setting.
- Usage errors raised by the option parser without a ctx are resolved against the context of the command being parsed. An example is a missing option value, `--name` given with nothing after it. The printed output of these errors is unchanged.
- `ctx.fail(...)` uses the setting of the context it is called on.

**Validation**

- These values are validated when the `Context` or the exception is constructed:
  - `usage_error_exit_code`
  - `exit_code`
- A value is rejected if any of these is true:
  - it is not an `int`
  - it is a `bool`
  - it is outside `0..255` inclusive
- `None` is always accepted. `0` and `255` are valid.
- A rejected value raises `ValueError` with this exact message, where `{value!r}` is the repr of the rejected value:
  - Context: `'usage_error_exit_code' must be an int between 0 and 255, got {value!r}.`
  - Exception: `'exit_code' must be an int between 0 and 255, got {value!r}.`
- An invalid value passed through `context_settings` raises this `ValueError` during context creation. The error is not a `ClickException`, so under `CliRunner` it appears as `result.exception`.

**Runtime**

- Standalone mode:
  - The process exits with the resolved code. Under `CliRunner` this is `Result.exit_code`.
  - The `Error: ...` output is printed as before, even when the code is `0`.
- Non-standalone mode: the exception propagates and its `exit_code` attribute reports the resolved value.
- Unaffected outcomes:
  - Non-usage `ClickException`s still exit `1` and ignore the setting. This includes `FileError`.
  - `Abort` still exits `1` with `Aborted!`.
  - `Exit(code)` and `ctx.exit(code)` keep their own code.
  - `--help` exits `0`.

## Examples

```python
@click.group(context_settings={"usage_error_exit_code": 64})
def cli(): ...

@cli.command(context_settings={"usage_error_exit_code": 70})
@click.option("--name", required=True)
def own(name): ...
```

| Command | Exit code | Reason |
|---|---|---|
| `cli nope` | 64 | `No such command 'nope'.`, group setting |
| `cli own` | 70 | `Missing option '--name'.`, subcommand setting |
| `cli` | 64 | Prints usage (no args is help) |

```python
ctx = click.Context(click.Command("x"), usage_error_exit_code=64)
click.UsageError("m", ctx=ctx).exit_code               # 64
click.UsageError("m", ctx=ctx, exit_code=5).exit_code  # 5
click.ClickException("m", exit_code=0).exit_code       # 0
click.UsageError("m").exit_code                        # 2
```

## Notes

- Keep all existing behaviour backward compatible. Without the new setting and keyword, every exit code and message is unchanged.
- Only the public API described above is in scope. Implement it under `src/click/`, mainly in `exceptions.py` and `core.py`.
- Tests are provided separately; do not rely on adding them.
