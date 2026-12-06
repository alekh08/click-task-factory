# Group options under custom help sections

**Motivation**

Commands with many options produce a long, flat `Options:` list in `--help` that is hard to scan. Users have long asked for a built-in way to group related options under their own headings, such as a `Network:` section next to the default `Options:` section, without depending on third-party libraries. This feature adds a `help_section` parameter to `click.Option` for that purpose.

**Requirements**

*Public API*

- `click.Option` gains a keyword parameter `help_section: str | None = None`.
- The value is stored unchanged as the attribute `Option.help_section`. There is no stripping and no case folding.
- `@click.option(...)` forwards `help_section`, as do other decorators that build an `Option`.

*Validation*

Validation happens at construction and must not rely on `assert`:

- `None` is accepted and is the default.
- Any non-empty `str`, including `str` subclasses, is accepted.
- Any other value raises `TypeError` with the message `'help_section' must be a str or None, not {type_name}.`, where `{type_name}` is `type(value).__name__`.
  - Example: `'help_section' must be a str or None, not int.`
  - This applies to `bool`, `bytes`, and `list` values too.
- `""` raises `ValueError` with the message `'help_section' must not be an empty string.`. This also applies when the option is passed through `@click.option`.
- `click.Argument(..., help_section=...)` raises `TypeError` with the message `__init__() got an unexpected keyword argument 'help_section'.`. The same applies when it is passed through `@click.argument`.

*Help rendering (`Command.format_options`)*

- **Ignored options:** Non-`Argument` parameters whose `get_help_record()` returns `None`, such as hidden options, are ignored completely. They create no section and do not affect section order.
- **Default section:** These options render in the default section with the usual translated heading `Options:`:
  - options with `help_section=None`;
  - parameters with no `help_section` attribute;
  - the automatic help option, which always renders here.

  A command with no sectioned options must render byte-for-byte identically to before.
- **Custom sections:** Each distinct `help_section` value gets its own section, written with `formatter.section(value)`, so the heading is the exact string followed by `:`.
  - Comparison is exact and case-sensitive, so `"Network"` and `"network"` are two sections.
  - A custom section is never merged with the default one. `help_section="Options"` produces a second, separate heading.
- **Section order:**
  - The default `Options` section comes first.
  - Custom sections follow immediately after it, ordered by the first visible option declared in each section.
  - This holds even if sectioned options are declared before unsectioned ones.
  - Within each section, options keep declaration order. The help option stays last in `Options`.
- **Empty sections:**
  - A custom section whose options are all hidden is not rendered.
  - If there are no visible unsectioned options and no help option (for example `add_help_option=False`), the `Options:` heading is omitted entirely.
- **Independent layout:** Each section's rows are written with a separate `formatter.write_dl()` call. Column widths are computed per section, so a long option name in one section does not widen the first column of any other section, including `Options`.
- **Groups:**
  - In `Group` help, all option sections, both default and custom, render before the `Commands:` section.
  - The `Positional arguments:` section is unaffected and still renders before `Options:`.

*Introspection*

- `Option.to_info_dict()` includes the key `"help_section"` only when `help_section` is not `None`. When it is `None`, the dict is exactly as before.
- Consequently:
  - `Command.to_info_dict()` and `Context.to_info_dict()` show the key only for options that set a section.
  - The automatic help option never has the key.
  - `Argument.to_info_dict()` is unchanged and never has the key.

**Examples**

```python
@click.command()
@click.option("--x", help="X help.")
@click.option("--host", help_section="Network", help="Server host.")
@click.option("--a-much-longer-option", help_section="Network", help="Long help.")
def cli(x, host, a_much_longer_option):
    pass
```

`cli --help` prints:

```
Usage: cli [OPTIONS]

Options:
  --x TEXT  X help.
  --help    Show this message and exit.

Network:
  --host TEXT                  Server host.
  --a-much-longer-option TEXT  Long help.
```

For a group with `@click.option("--host", help_section="Network")`, `@click.option("--verbose", is_flag=True)`, and one subcommand `sub`, the headings appear in this order: `Options:` (containing `--verbose`, `--help`), then `Network:` (containing `--host`), then `Commands:` (containing `sub`).

**Notes**

- Keep all existing behaviour backward compatible. Output and info dicts for options without `help_section` must not change.
- Use only the public contract described above.
- Implement the change under `src/click/`, primarily in `src/click/core.py`. Tests are provided separately, so do not rely on adding them.
