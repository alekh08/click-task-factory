# Configurable matching for shell completion candidates

**Motivation**

Click's built-in shell completion only offers candidates that start with the text being completed. CLIs with many subcommands, options or choices often share a common stem in different positions, such as `config`, `show-config` and `reconfig`. Typing `fig` or `cfg` then finds nothing. Users should be able to opt into looser matching per CLI or per sub-group, while the default stays as it is today.

**Requirements**

- Add a keyword parameter to `click.Context.__init__`: `completion_matching: str | None = None`.
  - It comes immediately after `show_default`.
  - It can also be supplied through `context_settings` on commands and groups, for example `@click.group(context_settings={"completion_matching": "substring"})`, or as an extra keyword to `make_context`.
- `Context.completion_matching` is a public attribute. It always holds the resolved value: `'prefix'`, `'substring'` or `'subsequence'`.
- Resolution:
  - `None` inherits the parent context's value.
  - A root context with `None` resolves to `'prefix'`.
  - An explicit valid value overrides the parent's value for that context, and its child contexts inherit it unless they set their own.
  - The parent's value is never changed.
  - A sub-group's `context_settings` therefore applies to that group and the contexts below it.
- Validation:
  - Allowed values are exactly `'prefix'`, `'substring'` and `'subsequence'`. The comparison is case-sensitive, so `'Prefix'` is invalid.
  - Any other non-`None` value raises `ValueError` while the `Context` is constructed, before any argument parsing. This includes `'fuzzy'`, `''` and non-strings such as `1`.
  - This applies to direct construction, to child contexts, and to values coming from `context_settings` via `make_context`.
  - The message is exactly:
    `completion_matching must be one of 'prefix', 'substring', 'subsequence', got {value!r}.`
    For example: `... got 'fuzzy'.` or `... got 1.`
- Matching semantics, where `c` is the candidate and `i` is the incomplete text:
  - `'prefix'`: `c.startswith(i)`. This is the current behaviour.
  - `'substring'`: `i in c`.
  - `'subsequence'`: the characters of `i` appear in `c` in order, not necessarily contiguously. Each candidate character is used at most once.
    - `'cfg'` matches `'config'`.
    - `'oo'` matches `'show-config'` but not `'config'`.
    - `'gfc'` does not match `'config'`.
  - An empty incomplete string matches every candidate in every mode.
- The setting applies to the following. In each case, use the setting of the context passed to the relevant `shell_complete` call.
  1. **Subcommand names in `Group.shell_complete`.** Uses the group's context. Hidden commands are still excluded.
  2. **Sibling command names offered by `Command.shell_complete` inside a `chain=True` group.** Uses the chain group's context. Commands already pending in that group are still excluded.
  3. **Option names in `Command.shell_complete`.** Uses the command's context.
     - Option strings are compared including their dashes. For example, under `'substring'`, `-col` matches both `--color` and `--no-color`.
     - Both primary and secondary option strings are candidates.
     - Option names are still offered only when the incomplete text is non-empty and starts with a non-alphanumeric character.
     - Hidden options are still excluded.
     - Non-`multiple` options already given on the command line are still excluded. `multiple=True` options are still offered.
  4. **`Choice.shell_complete`.** Uses the context of the command owning the parameter.
     - `case_sensitive=True` compares case-sensitively.
     - `case_sensitive=False` lower-cases both the candidate and the incomplete text before matching, in every mode.
     - The returned values are the same normalized choice strings as before.
- Command and option names are always compared case-sensitively. For example, under `'substring'`, `CON` matches nothing among lower-case command names.
- Matching candidates keep the same relative order they would have under `'prefix'`. They are never reordered by match quality.
  - Subcommands follow `Group.list_commands` order.
  - Options follow declaration order, with the help option last.
  - Choices follow declaration order.
- The following are unchanged and not affected by the setting:
  - Results from user-supplied `shell_complete` callbacks are returned unfiltered.
  - Completions from `File`, `Path` and other built-in types are unchanged. `File` and `Path` still return a single `CompletionItem(incomplete, type="file")` or `type="dir"`.
  - `Context.to_info_dict()`.
  - Normal command resolution and parsing.

**Examples**

```python
@click.group(context_settings={"completion_matching": "substring"})
def cli(): ...

@cli.command("show-config")
def show_config(): ...

@cli.command("config")
def config(): ...

@cli.command("deploy")
def deploy(): ...
```

Running with `_CLI_COMPLETE=bash_complete COMP_WORDS="cli fig" COMP_CWORD=1` exits with code 0 and outputs:

```
plain,config
plain,show-config
```

With `"completion_matching": "subsequence"` and an option `--env` of type `click.Choice(["dev-east", "prod-east", "staging", "prod-west"])`, completing `--env pe` yields `prod-east`, `prod-west`. Completing `--env sg` yields `staging`.

```python
click.Context(click.Command("cli"), completion_matching="fuzzy")
# ValueError: completion_matching must be one of 'prefix', 'substring', 'subsequence', got 'fuzzy'.
```

**Notes**

- Keep all existing behaviour backward compatible. With the default setting, completion results must be identical to the current results.
- Implement only through the public contract described above. The work happens under `src/click/`, mainly in `core.py`, `types.py` and `shell_completion.py`.
- Tests are provided separately. Do not rely on adding them.
